from fastapi import Depends, HTTPException, status, Request, Security
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.services.identity import resolve
from app.services.tokens import contract, verify

from app.core.config import settings
from app.core.database import get_db
from app.models.core import User
from app.services.access_policy import project_role, tenant_access, scoped_event
from app.schemas.auth import AuthContext
from app.services.auth_service import AuthService
from app.domain.exceptions import ProjectAccessDeniedError


security = HTTPBearer(auto_error=False)

class AuthenticationProvider:
    async def authenticate(self, request: Request, token: str, session: AsyncSession) -> AuthContext:
        raise NotImplementedError()

class VerifiedProvider(AuthenticationProvider):
    async def authenticate(self, request: Request, token: str, session: AsyncSession) -> AuthContext:
        cfg = contract()
        claims = await verify(token, cfg)
        user = await resolve(session, cfg, claims)
        return await AuthService.get_auth_context(session, user, cfg.directory or user.tenant_id,
                                                  external_subject=claims["sub"])


class DevelopmentProvider(AuthenticationProvider):
    async def authenticate(self, request: Request, token: str, session: AsyncSession) -> AuthContext:
        if settings.APPLICATION_ENV not in ["testing", "development"]:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only for testing")
        
        if not token.startswith("dev_"):
            raise HTTPException(status_code=401, detail="Invalid development credentials")
        user_id = token[4:]
        user = await session.execute(select(User).filter(User.id == user_id, User.disabled.is_(False)))
        user = user.scalar_one_or_none()
        
        if not user:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
            
        return await AuthService.get_auth_context(session, user, user.tenant_id)

def get_auth_provider() -> AuthenticationProvider:
    if settings.AUTH_PROVIDER == "development":
        return DevelopmentProvider()
    return VerifiedProvider()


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
