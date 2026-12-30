from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.models.core import User, Role, UserRole
from app.schemas.auth import AuthContext
from app.core.roles import ALLOWED_ROLE_SET

class AuthService:
    """Read existing identity mappings and legacy session display hints."""

    @classmethod
    async def fetch_clerk_profile(cls, provider_subject: str) -> tuple[Optional[str], Optional[str]]:
        """Fetch real email and full name from Clerk Backend API when JWT claims omit them."""
        from app.core.config import settings
        if not settings.CLERK_SECRET_KEY or not provider_subject or not provider_subject.startswith("user_"):
            return None, None
        import httpx
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.get(
                    f"https://api.clerk.com/v1/users/{provider_subject}",
                    headers={"Authorization": f"Bearer {settings.CLERK_SECRET_KEY}"},
                )
            if resp.status_code != 200:
                return None, None
            data = resp.json()
            emails = data.get("email_addresses") or []
            primary_id = data.get("primary_email_address_id")
            email = next(
                (e.get("email_address") for e in emails if e.get("id") == primary_id and e.get("email_address")),
                emails[0].get("email_address") if emails else None,
            )
            raw_name = " ".join(
                p for p in [data.get("first_name"), data.get("last_name")] if p
            )
            full_name = " ".join(raw_name.split()).strip() or data.get("username")
            return email, full_name
        except Exception:
            return None, None
    
    @classmethod
    async def get_user_by_identity(
        cls,
        session: AsyncSession,
        provider: str,
        provider_subject: str
    ) -> Optional[User]:
        from app.models.core import UserIdentity
        result = await session.execute(
            select(User)
            .join(UserIdentity, UserIdentity.user_id == User.id)
            .filter(UserIdentity.provider == provider, UserIdentity.provider_subject == provider_subject)
        )
        return result.scalar_one_or_none()

    @classmethod
    async def get_auth_context(
        cls, 
        session: AsyncSession, 
        user: User, 
        external_tenant_id: str
    ) -> AuthContext:
        """
        Constructs the authoritative AuthContext from the database for the given user.
        """
        from app.services.access_policy import memberships

        tenant_roles = (await session.scalars(
            select(Role.name).join(UserRole, UserRole.role_id == Role.id)
            .where(UserRole.user_id == user.id, Role.tenant_id == user.tenant_id)
        )).all()
        projects = await memberships(session, user.tenant_id, user.id)
        # Legacy display hints only. Policy always uses an exact persisted binding.
        roles = list(dict.fromkeys(role for role in [*tenant_roles, *projects.values()] if role in ALLOWED_ROLE_SET))
        accessible_projects = list(projects)
        permissions = []

        if roles:
            permissions.append("VIEW_QUALITY_EVENT")
        if any(r in roles for r in ["QA Auditor", "QA Manager", "Quality Governance", "System Administrator"]):
            permissions.append("VIEW_ALL_QUALITY_EVENTS")
            permissions.append("canViewAllTeams")
            
        if any(r in roles for r in ["System Administrator", "QA Manager"]):
            permissions.extend([
                "CREATE_QUALITY_EVENT", "EDIT_QUALITY_EVENT", "REVIEW_QUALITY_EVENT",
                "MAKE_DECISION", "PERFORM_EFFECTIVENESS_REVIEW", "MANAGE_USERS",
                "MANAGE_PROJECT", "MANAGE_CONFIGURATION",
                "canCreateEvent", "canEditEvent", "canReviewRebuttal", "canEscalate", 
                "canPerformRCA", "canCreateCAPA", "canReviewEffectiveness", "canCalibrate",
                "canViewExecutiveAnalytics", "canExportAuditPackage", "canManageSettings"
            ])
            if "System Administrator" in roles:
                permissions.append("canSubmitRebuttal")
                
        if "QA Auditor" in roles:
            permissions.extend([
                "CREATE_QUALITY_EVENT", "EDIT_QUALITY_EVENT", "REVIEW_QUALITY_EVENT",
                "canCreateEvent", "canEditEvent", "canReviewRebuttal", "canEscalate",
                "canPerformRCA", "canCalibrate", "canExportAuditPackage"
            ])
                
        if "Quality Governance" in roles:
            permissions.extend([
                "CREATE_QUALITY_EVENT", "EDIT_QUALITY_EVENT", "REVIEW_QUALITY_EVENT",
                "canCreateEvent", "canEditEvent", "canReviewRebuttal", "canEscalate",
                "canPerformRCA", "canCreateCAPA", "canReviewEffectiveness", "canCalibrate",
                "canViewExecutiveAnalytics", "canExportAuditPackage", "canManageSettings"
            ])
            
        if "Frontline Employee" in roles:
            permissions.extend([
                "CREATE_QUALITY_EVENT", "SUBMIT_REBUTTAL", "PERFORM_RCA", "MANAGE_CORRECTIVE_ACTION",
                "canSubmitRebuttal"
            ])
        
        return AuthContext(
            qems_user_id=user.id,
            qems_tenant_id=user.tenant_id,
            external_subject=user.entra_id_sub or "dev-sub",
            external_tenant_id=external_tenant_id,
            roles=list(roles),
            permissions=list(dict.fromkeys(permissions)),
            accessible_projects=list(accessible_projects),
            user_name=user.name,
            user_email=user.email,
        )
