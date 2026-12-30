from sqlalchemy import Boolean, DateTime, UniqueConstraint, Column, String, Text, ForeignKey, Table
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship
from .base import Base, UUIDMixin, TimestampMixin, TenantMixin

class Tenant(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "tenants"
    name = Column(String(255), nullable=False)
    entra_tenant_id = Column(String(255), unique=True, index=True, nullable=True)

class Project(Base, UUIDMixin, TimestampMixin, TenantMixin):
    __tablename__ = "projects"
    project_code = Column(String(50), unique=True, index=True, nullable=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    taxonomy_config = Column(JSONB, nullable=True)
    tenant = relationship("Tenant")

class User(Base, UUIDMixin, TimestampMixin, TenantMixin):
    __tablename__ = "users"
    disabled = Column(Boolean, nullable=False, server_default="false")
    email = Column(String(255), nullable=False, unique=True, index=True)
    name = Column(String(255), nullable=False)
    entra_id_sub = Column(String(255), unique=True, index=True, nullable=True) # Deprecated in favor of UserIdentity

class UserIdentity(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "user_identities"
    user_id = Column(String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    provider = Column(String(50), nullable=False) # e.g. "clerk", "entra"
    provider_subject = Column(String(255), nullable=False, index=True)
    # user = relationship("User", backref="identities")

class IdentityBinding(Base, UUIDMixin, TimestampMixin):
    """Only operator-reviewed bindings participate in authentication."""
    __tablename__ = "identity_bindings"
    tenant_id = Column(String(36), ForeignKey("tenants.id"), nullable=False)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    provider = Column(String(16), nullable=False)
    issuer = Column(String(255), nullable=False)
    subject = Column(String(255), nullable=False)
    revoked = Column(Boolean, nullable=False, server_default="false")
    valid_after = Column(DateTime(timezone=True))
    __table_args__ = (
        UniqueConstraint("provider", "issuer", "subject", name="uq_identity_principal"),
        UniqueConstraint("provider", "user_id", name="uq_identity_account"),
    )


class IdentityReview(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "identity_reviews"
    tenant_id = Column(String(36), nullable=False)
    user_id = Column(String(36), nullable=False)
    binding_id = Column(String(36), ForeignKey("identity_bindings.id"))
    operation = Column(String(24), nullable=False)
    ticket = Column(String(80), nullable=False)
    operator = Column(String(128), nullable=False)


class Role(Base, UUIDMixin, TimestampMixin, TenantMixin):
    __tablename__ = "roles"
    name = Column(String(255), nullable=False)

class Permission(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "permissions"
    name = Column(String(255), nullable=False, unique=True)

class UserRole(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "user_roles"
    user_id = Column(String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    role_id = Column(String(36), ForeignKey('roles.id', ondelete='CASCADE'), nullable=False, index=True)

class ProjectMember(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "project_members"
    project_id = Column(String(36), ForeignKey('projects.id', ondelete='CASCADE'), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    role = Column(String(50), nullable=False) # e.g. PROJECT_ADMIN, QA_MANAGER

class Team(Base, UUIDMixin, TimestampMixin, TenantMixin):
    __tablename__ = "teams"
    name = Column(String(255), nullable=False)

class DataScopeRule(Base, UUIDMixin, TimestampMixin, TenantMixin):
    __tablename__ = "data_scope_rules"
    user_id = Column(String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    entity_type = Column(String(100), nullable=False) # e.g. "team", "process"
    entity_id = Column(String(36), nullable=False) # the actual team_id or process_id allowed
    access_level = Column(String(50), nullable=False, default="read") # read, write
