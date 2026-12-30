from fastapi import Depends, HTTPException, status, Request, Security
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
import jwt
from jwt import PyJWKClient
import logging

from app.core.config import settings
from app.core.database import get_db
from app.models.core import User, Tenant
from app.services.access_policy import project_role, tenant_access, scoped_event
from app.schemas.auth import AuthContext
from app.services.auth_service import AuthService
from app.domain.exceptions import ProjectAccessDeniedError

logger = logging.getLogger(__name__)

security = HTTPBearer(auto_error=False)

class AuthenticationProvider:
    async def authenticate(self, request: Request, token: str, session: AsyncSession) -> AuthContext:
        raise NotImplementedError()

class ClerkAuthProvider(AuthenticationProvider):
    @staticmethod
    def _derive_issuer_from_pk(pub_key: str | None) -> str | None:
        if not pub_key:
            return None
        import base64
        parts = pub_key.split("_", 2)
        if len(parts) < 3:
            return None
        b64 = parts[2] + "=" * (-len(parts[2]) % 4)
        try:
            domain = base64.b64decode(b64).decode("utf-8").rstrip("$")
            return f"https://{domain}" if domain else None
        except Exception:
            return None

    def __init__(self):
        # The JWKS URL is derived from the issuer URL (or decoded from CLERK_PUBLISHABLE_KEY if omitted)
        issuer_url = settings.CLERK_ISSUER_URL or self._derive_issuer_from_pk(settings.CLERK_PUBLISHABLE_KEY)
        if not issuer_url:
            raise ValueError("CLERK_ISSUER_URL is required for Clerk authentication")
        
        jwks_url = f"{issuer_url.rstrip('/')}/.well-known/jwks.json"
        self.jwks_client = PyJWKClient(jwks_url)
        
    async def authenticate(self, request: Request, token: str, session: AsyncSession) -> AuthContext:
        try:
            signing_key = self.jwks_client.get_signing_key_from_jwt(token)
            
            payload = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                # We can validate azp (authorized party) or aud if configured, but keeping generic for now
                options={"verify_aud": False},
                leeway=300  # Add 5 minutes of leeway for clock drift in Docker/WSL
            )
            
            external_subject = payload.get("sub")
            if not external_subject:
                raise ValueError("Missing required claim 'sub' in token.")
                
            # Delegate to AuthService to map this identity
            user = await AuthService.get_user_by_identity(
                session=session,
                provider="clerk",
                provider_subject=external_subject
            )
            
            if not user:
                raise HTTPException(status_code=403, detail="Existing identity required")

            context = await AuthService.get_auth_context(session, user, external_tenant_id=user.tenant_id)
            return context
            
        except jwt.PyJWTError as e:
            logger.warning("JWT Validation Error")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Could not validate credentials",
                headers={"WWW-Authenticate": "Bearer"},
            )
        except HTTPException:
            raise
        except Exception as e:
            logger.warning("Authentication Error")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication failed. Please sign in again."
            )


class EntraOIDCProvider(AuthenticationProvider):
    def __init__(self):
        tenant_id = settings.MICROSOFT_TENANT_ID or "common"
        jwks_url = f"https://login.microsoftonline.com/{tenant_id}/discovery/v2.0/keys"
        self.jwks_client = PyJWKClient(jwks_url)
        
    async def authenticate(self, request: Request, token: str, session: AsyncSession) -> AuthContext:
        try:
            signing_key = self.jwks_client.get_signing_key_from_jwt(token)
            
            payload = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                audience=settings.MICROSOFT_CLIENT_ID,
                issuer=f"https://sts.windows.net/{settings.MICROSOFT_TENANT_ID}/" if settings.MICROSOFT_TENANT_ID else None
            )
            
            external_subject = payload.get("sub")
            external_tenant_id = payload.get("tid")
            if not external_subject or not external_tenant_id:
                raise ValueError("Missing subject or tenant")
            user = (await session.execute(
                select(User).join(Tenant, Tenant.id == User.tenant_id)
                .where(User.entra_id_sub == external_subject, Tenant.entra_tenant_id == external_tenant_id)
            )).scalar_one_or_none()
            if not user:
                raise HTTPException(status_code=401, detail="Existing identity required")

            return await AuthService.get_auth_context(session, user, external_tenant_id)
            
        except jwt.PyJWTError as e:
            logger.warning("JWT Validation Error")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Could not validate credentials",
                headers={"WWW-Authenticate": "Bearer"},
            )
        except Exception as e:
            logger.warning("Authentication Error")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication failed."
            )

class DevelopmentProvider(AuthenticationProvider):
    async def authenticate(self, request: Request, token: str, session: AsyncSession) -> AuthContext:
        if settings.APPLICATION_ENV not in ["testing", "development"]:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only for testing")
        
        user_id = token.replace("dev_", "")
        user = await session.execute(select(User).filter(User.id == user_id))
        user = user.scalar_one_or_none()
        
        if not user:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
            
        return await AuthService.get_auth_context(session, user, user.tenant_id)

_cached_auth_provider: AuthenticationProvider | None = None
_cached_provider_name: str | None = None

# Factory pattern to choose provider (cached so PyJWKClient retains its JWKS key cache across requests)
def get_auth_provider() -> AuthenticationProvider:
    global _cached_auth_provider, _cached_provider_name
    if _cached_auth_provider is None or _cached_provider_name != settings.AUTH_PROVIDER:
        if settings.AUTH_PROVIDER == "clerk":
            _cached_auth_provider = ClerkAuthProvider()
        elif settings.AUTH_PROVIDER == "development":
            _cached_auth_provider = DevelopmentProvider()
        else:
            _cached_auth_provider = EntraOIDCProvider()
        _cached_provider_name = settings.AUTH_PROVIDER
    return _cached_auth_provider

async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Security(security),
    session: AsyncSession = Depends(get_db)
) -> AuthContext:
    if not credentials:
        raise HTTPException(status_code=401, detail="Not authenticated")
    provider = get_auth_provider()
    return await provider.authenticate(request, credentials.credentials, session)


def require_tenant(capability: str):
    async def dependency(auth: AuthContext = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
        await tenant_access(db, auth, capability)
        return auth
    return dependency


async def require_project_access(
    project_id: str,
    auth_context: AuthContext = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> AuthContext:
    if project_id not in auth_context.accessible_projects:
        raise ProjectAccessDeniedError(user_id=auth_context.qems_user_id, project_id=project_id)
    role = await project_role(session, auth_context.qems_tenant_id, auth_context.qems_user_id,
                              project_id, "VIEW_QUALITY_EVENT")
    return auth_context.model_copy(update={"roles": [role], "accessible_projects": [project_id], "permissions": []})


def require_permissions(required_permissions: list[str]):
    async def dependency(project_id: str, auth: AuthContext = Depends(require_project_access),
                         db: AsyncSession = Depends(get_db)):
        for capability in required_permissions:
            await project_role(db, auth.qems_tenant_id, auth.qems_user_id, project_id, capability)
        return auth
    return dependency


def require_event(capability: str):
    async def dependency(project_id: str, event_id: str, auth: AuthContext = Depends(get_current_user),
                         db: AsyncSession = Depends(get_db)):
        if project_id not in auth.accessible_projects:
            raise HTTPException(status_code=403, detail="Project access denied")
        await scoped_event(db, auth, project_id, event_id, capability)
        return auth.model_copy(update={"roles": [], "permissions": [], "accessible_projects": [project_id]})
    return dependency
