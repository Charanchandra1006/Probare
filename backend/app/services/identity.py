"""Operator-only reconciliation. No HTTP caller can create or change a binding."""
import re

from fastapi import HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert

from app.models.core import IdentityBinding as Binding, IdentityReview, Tenant, User, UserIdentity
from app.services.tokens import contract


async def resolve(session, cfg, claims):
    stmt = (select(User, Binding.valid_after)
            .join(Binding, Binding.user_id == User.id)
            .join(Tenant, Tenant.id == User.tenant_id)
            .where(Binding.provider == cfg.provider, Binding.issuer == cfg.issuer,
                   Binding.subject == claims["sub"], Binding.tenant_id == User.tenant_id,
                   Binding.revoked.is_(False), User.disabled.is_(False))
            .with_for_update(read=True, of=Binding))
    if cfg.directory:
        stmt = stmt.where(Tenant.entra_tenant_id == cfg.directory)
    row = (await session.execute(stmt.execution_options(populate_existing=True))).one_or_none()
    if not row or (row.valid_after and claims["iat"] <= row.valid_after.timestamp()):
        raise HTTPException(403, "Account approval required. Contact your administrator or sign in again.")
    return row.User


def require(condition):
    if not condition:
        raise ValueError("Review required. Check the approved account, directory and identity history.")


async def record(db, user, binding, operation, ticket):
    operator = await db.scalar(text("SELECT session_user"))
    db.add(IdentityReview(tenant_id=user.tenant_id, user_id=user.id, binding_id=binding,
                          operation=operation, ticket=ticket, operator=operator))
    await db.flush()


async def review(db, *, tenant_id, user_id, operation, ticket, issuer=None, subject=None):
    """Run within one operator transaction after independent ownership review.

    bind = approve an unambiguous account. reconcile = adjudicate disputed historical
    records with separate proof. Neither operation transfers an existing binding.
    """
    require(re.fullmatch(r"[A-Za-z0-9_-]{1,80}", ticket))
    stmt = select(User).filter_by(id=user_id, tenant_id=tenant_id)
    # A protected request takes a shared binding lock before an M01 user lock.
    # Never wait for that binding while holding an exclusive user lock.
    if operation not in ("revoke", "restore"):
        stmt = stmt.with_for_update()
    user = await db.scalar(stmt.execution_options(populate_existing=True))
    require(user is not None)
    if operation in ("disable", "enable"):
        disabled = operation == "disable"
        if disabled == user.disabled:
            return
        user.disabled = disabled
        if not disabled:
            for binding in await db.scalars(select(Binding).filter_by(user_id=user_id).with_for_update()):
                binding.valid_after = func.clock_timestamp()
        await record(db, user, None, operation, ticket)
        return

    cfg = contract()
    require(issuer == cfg.issuer and isinstance(subject, str)
            and re.fullmatch(r"[^\s\x00-\x1f]{1,255}", subject))
    if cfg.provider == "clerk":
        require(subject.startswith("user_"))
    if cfg.directory:
        require(await db.scalar(select(Tenant.id).filter_by(
            id=tenant_id, entra_tenant_id=cfg.directory).with_for_update(read=True)))
    principal = dict(provider=cfg.provider, issuer=issuer, subject=subject)
    if operation in ("revoke", "restore"):
        binding = await db.scalar(select(Binding).filter_by(**principal, tenant_id=tenant_id,
                                                           user_id=user_id).with_for_update()
                                  .execution_options(populate_existing=True))
        require(binding is not None)
        if binding.revoked != (operation == "revoke"):
            binding.revoked = operation == "revoke"
            binding.valid_after = func.clock_timestamp()
            await record(db, user, binding.id, operation, ticket)
        return binding.id

    require(operation in ("bind", "reconcile") and not user.disabled)
    if operation == "bind":
        historical = (await db.execute(select(UserIdentity.user_id, UserIdentity.provider_subject)
                      .where(UserIdentity.provider == cfg.provider,
                             (UserIdentity.user_id == user_id) | (UserIdentity.provider_subject == subject)))).all()
        require(not historical or historical == [(user_id, subject)])
        if cfg.directory:
            require(user.entra_id_sub in (None, subject))
            require(not await db.scalar(select(User.id).where(User.entra_id_sub == subject, User.id != user_id)))

    created = await db.scalar(insert(Binding).values(**principal, tenant_id=tenant_id, user_id=user_id)
                              .on_conflict_do_nothing().returning(Binding.id))
    if created:
        await record(db, user, created, operation, ticket)
        return created
    existing = await db.scalar(select(Binding.id).filter_by(**principal, user_id=user_id,
                                                            tenant_id=tenant_id, revoked=False))
    require(existing is not None)
    return existing


async def enroll(db, *, tenant_id, user_id, name, email, issuer, subject, ticket):
    """Operator-supplied stable account ID and verified contact. Never match by email."""
    async with db.begin_nested():
        return await _enroll(db, tenant_id, user_id, name, email, issuer, subject, ticket)


async def _enroll(db, tenant_id, user_id, name, email, issuer, subject, ticket):
    require(name.strip() and name != "New User" and email == email.strip().lower()
            and "@" in email and not email.endswith(("@demo.internal", "@clerk.local")))
    created = await db.scalar(insert(User).values(id=user_id, tenant_id=tenant_id, name=name, email=email)
                              .on_conflict_do_nothing().returning(User.id))
    if not created:
        # Only exact replays of a completed enrollment are idempotent.
        prior = await db.scalar(select(Binding.id).join(User, User.id == Binding.user_id)
                                .join(IdentityReview, IdentityReview.binding_id == Binding.id)
                                .where(User.id == user_id, User.email == email, User.name == name,
                                       User.tenant_id == tenant_id, User.disabled.is_(False),
                                       Binding.tenant_id == tenant_id, Binding.issuer == issuer,
                                       Binding.subject == subject, Binding.revoked.is_(False),
                                       IdentityReview.ticket == ticket, IdentityReview.operation == "bind"))
        require(prior and issuer == contract().issuer)
        return prior
    require(not await db.scalar(select(User.id).where(func.lower(func.trim(User.email)) == email,
                                                      User.id != user_id)))
    return await review(db, tenant_id=tenant_id, user_id=user_id, operation="bind",
                        issuer=issuer, subject=subject, ticket=ticket)
