from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.models.core import User, Role, UserRole
from app.schemas.auth import AuthContext
from app.core.roles import ALLOWED_ROLE_SET

class AuthService:
    """Read existing identity mappings and legacy session display hints."""

    @classmethod
    async def get_auth_context(
        cls, 
        session: AsyncSession, 
        user: User, 
        external_tenant_id: str,
        external_subject: str | None = None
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
            external_subject=external_subject or user.entra_id_sub or "dev-sub",
            external_tenant_id=external_tenant_id,
            roles=list(roles),
            permissions=list(dict.fromkeys(permissions)),
            accessible_projects=list(accessible_projects),
            project_roles=projects,
            can_create_project=not user.disabled and tenant_roles.count("System Administrator") == 1,
            user_name=user.name,
            user_email=user.email,
        )
