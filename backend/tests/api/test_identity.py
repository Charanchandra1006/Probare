"""Signed synthetic identities against the mounted application, no provider network."""
import asyncio
import time
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import select

from app.core.config import settings
from app.models.core import Tenant, User, UserIdentity, Project, ProjectMember

pytestmark = pytest.mark.asyncio
ME = "/api/v1/auth/me"
WEB = "https://web.example.invalid"
ISS = "https://issuer.example.invalid"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def claims(sub):
    now = int(time.time())
    return dict(sub=sub, iss=ISS, azp=WEB, sid="sess_example", v=2, exp=now+60, nbf=now-1, iat=now)


def bearer(data, key=KEY, kid="one", typ="JWT"):
    return {"Authorization": "Bearer " + jwt.encode(data, key, algorithm="RS256",
                                                    headers={"kid": kid, "typ": typ})}


@pytest.fixture
async def account(db_session, monkeypatch):
    monkeypatch.setattr(settings, "AUTH_PROVIDER", "clerk")
    monkeypatch.setattr(settings, "CLERK_ISSUER_URL", ISS)
    from app.services import tokens
    tokens.cache.cache_clear()
    monkeypatch.setattr(settings, "CLERK_AUTHORIZED_PARTIES", [WEB])

    async def documents(url):
        assert url == ISS + "/.well-known/jwks.json"
        return {"keys": [jwk(KEY, "one")]}

    monkeypatch.setattr(tokens, "document", documents)
    tid = str(uuid4())
    tenant = Tenant(name="Test", entra_tenant_id=tid)
    db_session.add(tenant)
    await db_session.flush()
    user = User(name="Test", email=tid+"@example.invalid", tenant_id=tenant.id)
    db_session.add(user)
    await db_session.flush()
    sub = "user_" + uuid4().hex
    db_session.add(UserIdentity(provider="clerk", provider_subject=sub, user_id=user.id))
    await db_session.commit()
    return tenant, user, sub


@pytest.mark.parametrize("case", ["issuer", "expiry", "party", "unreviewed"])
async def test_legacy_contract(client, account, monkeypatch, case):
    data = claims(account[2])
    if case == "issuer":
        data["iss"] = WEB
    elif case == "expiry":
        del data["exp"]
    elif case == "party":
        data["azp"] = ISS
    response = await client.get(ME, headers=bearer(data))
    assert response.status_code == (403 if case == "unreviewed" else 401)


def jwk(key, kid):
    return {**jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key(), as_dict=True), "kid": kid}


def approval(account, operation="bind", issuer=ISS):
    tenant, user, sub = account
    return dict(tenant_id=tenant.id, user_id=user.id, issuer=issuer, subject=sub,
                operation=operation, ticket="approved-123")


async def apply(db, account, operation="bind", issuer=ISS):
    from app.services.identity import review
    binding = await review(db, **approval(account, operation, issuer))
    await db.commit()
    return binding


@pytest.mark.parametrize("field,value", [
    ("exp", -1), ("nbf", 9999999999), ("iat", 9999999999), ("iat", "123"),
    ("sub", ""), ("iss", None), ("sub", None), ("azp", None), ("iat", None),
    ("nbf", None), ("sid", None), ("sid", "other"), ("v", None), ("v", 1), ("v", 2.0),
    ("act", {}), ("sts", "pending"), ("aud", "another"), ("aud", []),
    ("azp", "http://127.0.0.1:50000"), ("azp", WEB+".attacker.invalid")
])
async def test_clerk_rejected(client, account, field, value):
    data = claims(account[2])
    if value is None:
        del data[field]
    else:
        data[field] = value
    assert (await client.get(ME, headers=bearer(data))).status_code == 401


async def test_lifecycle(client, account, db_session):
    from app.models.core import IdentityReview
    from app.services.identity import review
    tenant, user, sub = account
    binding = await apply(db_session, account)
    data = dict(claims(sub), roles=["System Administrator"], email="other@example.invalid")
    auth = bearer(data)
    response = await client.get(ME, headers=auth)
    assert response.status_code == 200
    assert response.json()["external_subject"] == sub
    assert response.json()["roles"] == response.json()["accessible_projects"] == []
    assert (await client.post("/api/v1/auth/register", headers=auth)).status_code == 200
    project = Project(tenant_id=tenant.id, name="Local")
    db_session.add(project)
    await db_session.flush()
    member = ProjectMember(user_id=user.id, project_id=project.id, role="QA Auditor")
    db_session.add(member)
    await db_session.commit()
    assert (await client.get(ME, headers=auth)).json()["accessible_projects"] == [project.id]
    await db_session.delete(member)
    await db_session.commit()
    assert (await client.get(ME, headers=auth)).json()["accessible_projects"] == []
    assert (await client.get(f"/api/v1/projects/{project.id}/users", headers=auth)).status_code == 403
    assert not await db_session.scalar(select(ProjectMember).filter_by(user_id=user.id))
    await apply(db_session, account, "revoke")
    assert (await client.get(ME, headers=auth)).status_code == 403
    with pytest.raises(ValueError):
        await review(db_session, **approval(account))
    await db_session.commit()
    await apply(db_session, account, "restore")
    assert (await client.get(ME, headers=auth)).status_code == 403
    await apply(db_session, account, "disable")
    fresh = bearer(dict(data, iat=int(time.time()) + 3))
    assert (await client.get(ME, headers=fresh)).status_code == 403
    await apply(db_session, account, "enable")
    assert (await client.get(ME, headers=auth)).status_code == 403
    assert (await client.get(ME, headers=fresh)).status_code == 200
    reviews = (await db_session.scalars(select(IdentityReview).filter_by(user_id=user.id))).all()
    assert {r.operation for r in reviews} == {"bind", "disable", "enable", "revoke", "restore"}
    assert all(r.operator and r.ticket and r.binding_id in (None, binding) for r in reviews)


async def test_desktop_and_audience(account, db_session, client, monkeypatch):
    await apply(db_session, account)
    monkeypatch.setattr(settings, "CLERK_ALLOW_ELECTRON_LOOPBACK", True)
    data = dict(claims(account[2]), azp="http://127.0.0.1:50212")
    assert (await client.get(ME, headers=bearer(data))).status_code == 200
    for origin in ("http://localhost:50212", "http://127.0.0.1:80", "http://127.0.0.1:70000", "null"):
        assert (await client.get(ME, headers=bearer(dict(data, azp=origin)))).status_code == 401
    monkeypatch.setattr(settings, "CLERK_AUDIENCE", "approved")
    for aud, status in [(None, 401), ("wrong", 401), ("approved", 200)]:
        assert (await client.get(ME, headers=bearer(dict(data, aud=aud)))).status_code == status


@pytest.mark.parametrize("field,value", [
    ("CLERK_ISSUER_URL", None), ("CLERK_ISSUER_URL", "http://example.invalid"),
    ("CLERK_AUTHORIZED_PARTIES", []), ("CLERK_AUTHORIZED_PARTIES", ["*"]),
    ("AUTH_PROVIDER", "other"), ("AUTH_PROVIDER", "entra")
])
async def test_no_configuration_fallback(account, client, monkeypatch, field, value):
    monkeypatch.setattr(settings, field, value)
    assert (await client.get(ME, headers=bearer(claims(account[2])))).status_code == 503


async def test_collision_and_reconciliation(account, db_session, client):
    from app.services.identity import review
    tenant, user, sub = account
    other = Tenant(name="Other")
    db_session.add(other)
    await db_session.flush()
    second = User(tenant_id=other.id, name="Second", email=other.id+"@example.invalid")
    db_session.add(second)
    await db_session.flush()
    db_session.add(UserIdentity(provider="clerk", provider_subject=sub, user_id=second.id))
    await db_session.commit()
    for target in [account, (other, user, sub), (other, second, sub)]:
        with pytest.raises(ValueError):
            await review(db_session, **approval(target))
    await db_session.commit()
    assert (await client.get(ME, headers=bearer(claims(sub)))).status_code == 403
    await apply(db_session, account, "reconcile")
    with pytest.raises(ValueError):
        await review(db_session, **approval((other, second, sub), "reconcile"))
    await db_session.commit()
    res = await client.get(ME, headers=bearer(dict(claims(sub), email=second.email)))
    assert res.json()["qems_user_id"] == user.id
    forged = bearer(dict(claims("user_another"), email=user.email, email_verified=True))
    for method, path in [(client.get, ME), (client.post, "/api/v1/auth/register")]:
        assert (await method(path, headers=forged)).status_code == 403


async def test_parallel_enrollment(account, TestingSessionLocal, client, db_session):
    from app.services.identity import enroll
    from app.models.core import IdentityReview, IdentityBinding
    tenant, user, sub = account
    uid = str(uuid4())
    params = dict(tenant_id=tenant.id, user_id=uid, name="New Account", email=uid+"@example.invalid",
                  issuer=ISS, subject="user_"+uid, ticket="case_2")

    async def provision(**changes):
        async with TestingSessionLocal.begin() as session:
            return await enroll(session, **{**params, **changes})

    ids = await asyncio.gather(provision(), provision())
    assert ids[0] == ids[1]
    assert (await db_session.scalars(select(IdentityReview.binding_id).filter_by(user_id=uid))).all() == [ids[0]]
    auth = bearer(claims(params["subject"]))
    responses = await asyncio.gather(client.get(ME, headers=auth), client.get(ME, headers=auth))
    assert all(r.json()["qems_user_id"] == uid and r.json()["roles"] == [] for r in responses)
    conflicting = str(uuid4())
    with pytest.raises(ValueError):
        await provision(user_id=conflicting, email=conflicting+"@example.invalid")
    with pytest.raises(ValueError):
        await provision(user_id=conflicting, email=user.email, subject="user_else")
    assert not await db_session.get(User, conflicting)
    assert not await db_session.scalar(select(IdentityBinding).filter_by(user_id=user.id))


@pytest.mark.parametrize("version", ["1.0", "2.0"])
async def test_entra(account, db_session, monkeypatch, client, version):
    from app.services import tokens
    tenant, user, sub = account
    tid = tenant.entra_tenant_id
    user.entra_id_sub = sub
    await db_session.commit()
    audience = "api://synthetic" if version == "1.0" else str(uuid4())
    party = str(uuid4())
    field = "appid" if version == "1.0" else "azp"
    root = "https://login.microsoftonline.com/"
    suffix = "" if version == "1.0" else "/v2.0"
    issuer = f"https://sts.windows.net/{tid}/" if version == "1.0" else root + tid + suffix
    for name, value in dict(AUTH_PROVIDER="entra", MICROSOFT_TENANT_ID=tid, ENTRA_TOKEN_VERSION=version,
                            ENTRA_API_SCOPE="access", ENTRA_API_AUDIENCE=audience,
                            ENTRA_AUTHORIZED_CLIENTS=[party]).items():
        monkeypatch.setattr(settings, name, value)
    requested = []

    async def metadata(url):
        requested.append(url)
        if len(requested) == 1:
            return {"issuer": issuer, "jwks_uri": root+"common/discovery/keys"}
        return {"keys": [dict(jwk(KEY, "one"), issuer=issuer)]}

    monkeypatch.setattr(tokens, "document", metadata)
    data = {k: v for k, v in claims(sub).items() if k in ("sub", "exp", "iat", "nbf")}
    data.update(iss=issuer, tid=tid, ver=version, scp="read access", aud=audience)
    data[field] = party
    assert (await client.get(ME, headers=bearer(data))).status_code == 403
    await apply(db_session, account, issuer=issuer)
    res = await client.get(ME, headers=bearer(data))
    assert res.status_code == 200 and res.json()["external_tenant_id"] == tid
    assert requested == [root + tid + suffix + "/.well-known/openid-configuration", root+"common/discovery/keys"]
    for key, wrong in [("tid", str(uuid4())), ("iss", ISS), (field, str(uuid4())), ("ver", "0"),
                       ("aud", str(uuid4())), ("scp", None), ("scp", "no_access"), ("idtyp", "app")]:
        bad = {**data, key: wrong}
        if wrong is None:
            del bad[key]
        assert (await client.get(ME, headers=bearer(bad))).status_code == 401
    tenant.entra_tenant_id = str(uuid4())
    await db_session.commit()
    assert (await client.get(ME, headers=bearer(data))).status_code == 403


async def test_keys(account, db_session, client, monkeypatch):
    from app.services import tokens
    await apply(db_session, account)
    data = claims(account[2])
    second = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    requests = []

    async def keys(url):
        requests.append(url)
        if len(requests) == 1:
            return {"keys": [jwk(KEY, "one")]}
        if len(requests) == 2:
            return {"keys": [jwk(second, "two")]}
        raise TimeoutError("synthetic-sensitive")

    monkeypatch.setattr(tokens, "document", keys)
    first, rotated = bearer(data), bearer(data, second, "two")
    assert (await client.get(ME, headers=bearer(data, typ="other"))).status_code == 401
    assert (await client.get(ME, headers={"Authorization": "Bearer malformed"})).status_code == 401
    alt = jwt.encode(data, KEY, algorithm="RS512", headers={"kid": "one"})
    assert (await client.get(ME, headers={"Authorization": "Bearer "+alt})).status_code == 401
    assert not requests
    assert (await client.get(ME, headers=first)).status_code == 200
    assert (await client.get(ME, headers=bearer(data, second))).status_code == 401
    assert (await client.get(ME, headers=rotated)).status_code == 401
    assert len(requests) == 1
    cache = tokens.cache(tokens.contract())
    cache.retry = 0
    responses = await asyncio.gather(client.get(ME, headers=rotated), client.get(ME, headers=rotated))
    assert [r.status_code for r in responses] == [200, 200] and len(requests) == 2
    assert (await client.get(ME, headers=first)).status_code == 401
    cache.expires = cache.retry = 0
    for _ in range(2):
        failed = await client.get(ME, headers=rotated)
        assert failed.status_code == 503 and "synthetic-sensitive" not in failed.text
    assert len(requests) == 3


async def test_wrong_directory_and_audit_rollback(account, db_session, client):
    from app.services.identity import review
    from app.models.core import IdentityBinding
    bad = {**approval(account), "ticket": ""}
    with pytest.raises(ValueError):
        async with db_session.begin_nested():
            await review(db_session, **bad)
    assert not await db_session.scalar(select(IdentityBinding).filter_by(subject=account[2]))
    with pytest.raises(ValueError):
        await review(db_session, **approval(account, issuer=WEB))
    assert (await client.get(ME, headers=bearer(claims(account[2])))).status_code == 403


async def test_admin_recovery(account, db_session, client):
    from app.models.core import Role, UserRole
    tenant, user, sub = account
    role = Role(tenant_id=tenant.id, name="System Administrator")
    sibling = Project(tenant_id=tenant.id, name="Private")
    db_session.add_all([role, sibling])
    await db_session.flush()
    db_session.add(UserRole(user_id=user.id, role_id=role.id))
    await db_session.commit()
    path = "/api/v1/projects"
    auth = bearer(claims(sub))
    assert (await client.post(path, headers=auth, json={"name": "Held"})).status_code == 403
    await apply(db_session, account)
    created = await client.post(path, headers=auth, json={"name": "Approved"})
    assert created.status_code == 200
    assert (await client.get(ME, headers=auth)).json()["accessible_projects"] == [created.json()["id"]]
    assert (await client.get(f"{path}/{sibling.id}/users", headers=auth)).status_code == 403
    await apply(db_session, account, "disable")
    assert (await client.post(path, headers=auth, json={"name": "Disabled"})).status_code == 403


async def test_competing_review(account, db_session, TestingSessionLocal, client):
    from app.models.core import IdentityBinding, IdentityReview
    from app.services.identity import review
    tenant, user, sub = account
    other = Tenant(name="Second")
    db_session.add(other)
    await db_session.flush()
    second = User(tenant_id=other.id, name="Another", email=other.id+"@example.invalid")
    db_session.add(second)
    await db_session.commit()

    async def approve(target):
        async with TestingSessionLocal.begin() as session:
            return await review(session, **approval(target, "reconcile"))

    results = await asyncio.gather(approve(account), approve((other, second, sub)), return_exceptions=True)
    assert sum(isinstance(r, ValueError) for r in results) == 1
    row = (await db_session.scalars(select(IdentityBinding).filter_by(subject=sub))).one()
    assert row.id in results
    assert (await db_session.scalars(select(IdentityReview.user_id).filter_by(binding_id=row.id))).all() == [row.user_id]
    session = (await client.get(ME, headers=bearer(claims(sub)))).json()
    assert (session["qems_user_id"], session["qems_tenant_id"]) == (row.user_id, row.tenant_id)


async def test_invalid_key_document(account, monkeypatch, client):
    from app.services import tokens
    async def duplicated(url):
        return {"keys": [jwk(KEY, "one"), jwk(KEY, "one")]}
    monkeypatch.setattr(tokens, "document", duplicated)
    assert (await client.get(ME, headers=bearer(claims(account[2])))).status_code == 503
