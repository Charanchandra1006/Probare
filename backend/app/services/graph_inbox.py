"""Inbound basic Outlook notifications only. No Graph calls or implicit provisioning."""
import hashlib
import hmac
import json
import re
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.core.config import settings
from app.models.core import Project, Tenant, User
from app.models.integration import AuditEvent, IntegrationEvent, MicrosoftResourceMapping, MicrosoftSubscription
from app.models.quality import QualityEvent


class Unverified(ValueError):
    pass


def require(condition):
    if not condition:
        raise Unverified()


def enabled():
    key = settings.MS_GRAPH_WEBHOOK_SECRET or ""
    return (settings.MS_GRAPH_WEBHOOK_ENABLED and settings.MS_GRAPH_PROVIDER.lower() == "graph"
            and len(key.strip()) >= 32)


def digest(*parts):
    return hashlib.sha256(json.dumps(parts, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def proof(*parts):
    require(enabled())
    return hmac.digest(settings.MS_GRAPH_WEBHOOK_SECRET.encode(), digest(*parts).encode(), "sha256").hex()


def client_state(sub, directory):
    # Provision with a fresh local UUID before Graph returns its external subscription ID.
    return proof("state-v1", sub.id, sub.tenant_id, sub.project_id, directory, sub.resource, sub.audit_actor_id)


def guid(value):
    require(isinstance(value, str) and len(value) == 36 and str(UUID(value)) == value.lower())
    return value.lower()


def owner_stamp(sub, directory):
    return digest(sub.id, sub.subscription_id, sub.tenant_id, sub.project_id, directory, sub.resource,
                  sub.audit_actor_id, sub.expiration_date.astimezone(timezone.utc).isoformat())


async def ownership(db, sid, *, worker=False):
    stmt = (select(MicrosoftSubscription, Tenant.entra_tenant_id)
            .join(Tenant, Tenant.id == MicrosoftSubscription.tenant_id)
            .join(Project, (Project.id == MicrosoftSubscription.project_id) & (Project.tenant_id == Tenant.id))
            .join(User, (User.id == MicrosoftSubscription.audit_actor_id) & (User.tenant_id == Tenant.id))
            .where(MicrosoftSubscription.subscription_id == sid, User.disabled.is_(True))
            .execution_options(populate_existing=True))
    # Shared owner locks. Serialize lifecycle transitions on the subscription alone.
    if worker:
        await db.scalar(select(MicrosoftSubscription.id).filter_by(subscription_id=sid).with_for_update())
    row = (await db.execute(stmt.with_for_update(read=True))).one_or_none()
    require(row and row[0].lifecycle_status in ("active", "missed", "reauthorizationRequired", "subscriptionRemoved"))
    sub, directory = row
    require(sub.expiration_date > datetime.now(timezone.utc))
    parts = sub.resource.strip("/").split("/")
    require(len(parts) == 3 and parts[0].lower() == "users" and parts[2].lower() == "messages")
    return sub, guid(directory), guid(parts[1])


async def target(db, sub, *, external=None, ref=None):
    query = (select(MicrosoftResourceMapping)
             .join(QualityEvent, QualityEvent.id == MicrosoftResourceMapping.internal_entity_id)
             .where(MicrosoftResourceMapping.subscription_ref == sub.id,
                    MicrosoftResourceMapping.tenant_id == sub.tenant_id,
                    MicrosoftResourceMapping.microsoft_resource_type == "message",
                    MicrosoftResourceMapping.internal_entity_type == "QualityEvent",
                    QualityEvent.tenant_id == sub.tenant_id, QualityEvent.project_id == sub.project_id))
    if external is not None:
        query = query.where(MicrosoftResourceMapping.microsoft_resource_id == external)
    else:
        query = query.where(MicrosoftResourceMapping.id == ref)
    mapping = (await db.execute(query.with_for_update(read=True).execution_options(populate_existing=True))).scalar_one_or_none()
    require(mapping)
    return mapping


def stamp(mapping):
    return digest(mapping.id, mapping.microsoft_resource_id, mapping.internal_entity_id)


def notification(item, mailbox, directory):
    require(("changeType" in item) != ("lifecycleEvent" in item))
    require("encryptedContent" not in item)
    if "lifecycleEvent" in item:
        kind = item["lifecycleEvent"]
        require(kind in ("subscriptionRemoved", "missed", "reauthorizationRequired"))
        require("resource" not in item and "resourceData" not in item)
        return kind, None, None

    kind = item["changeType"]
    require(kind in ("created", "updated", "deleted"))
    path = item.get("resource")
    require(isinstance(path, str))
    parts = path.removeprefix("/").split("/")
    require(len(parts) == 4 and parts[0].lower() == "users" and parts[2].lower() == "messages")
    require(parts[1].lower() in (mailbox, mailbox+"@"+directory))
    external = parts[3]
    require(re.fullmatch(r"[a-zA-Z0-9_=+.-]{1,255}", external) and external not in (".", ".."))
    data = item.get("resourceData", {})
    require(isinstance(data, dict) and data.get("id", external) == external)
    resource_type = data.get("@odata.type", "#Microsoft.Graph.Message")
    require(isinstance(resource_type, str) and resource_type.lower() == "#microsoft.graph.message")
    if "@odata.id" in data:
        require(isinstance(data["@odata.id"], str))
        linked = data["@odata.id"].removeprefix("/").split("/")
        require(len(linked) == 4 and linked[3] == external and linked[0].lower() == "users"
                and linked[1].lower() in (mailbox, mailbox+"@"+directory) and linked[2].lower() == "messages")
    return kind, external, data.get("@odata.etag")


async def enqueue(db, item):
    require(isinstance(item, dict))
    sid = guid(item.get("subscriptionId"))
    sub, directory, mailbox = await ownership(db, sid)
    state = item.get("clientState")
    require(isinstance(state, str) and state.isascii() and hmac.compare_digest(state, client_state(sub, directory)))
    require(guid(item.get("tenantId")) == directory)
    expiry = item.get("subscriptionExpirationDateTime")
    require(isinstance(expiry, str) and datetime.fromisoformat(expiry) == sub.expiration_date)
    kind, external, version = notification(item, mailbox, directory)
    payload = {"kind": kind}
    if external:
        mapping = await target(db, sub, external=external)
        payload.update(mapping=mapping.id, target=stamp(mapping))
    if "id" in item:
        require(isinstance(item["id"], str) and 0 < len(item["id"]) <= 255)
        identity = ["id", item["id"]]
    elif external:
        # Do not collapse unrelated updates if neither a notification ID nor a version is available.
        require(kind != "updated" or (isinstance(version, str) and version.strip()))
        identity = ["resource", kind, external, version if kind == "updated" else None]
    else:
        identity = ["lifecycle", kind, sub.expiration_date.isoformat()]
    key = "graph-v1:" + digest(sub.tenant_id, sub.project_id, sub.id, sid, identity)
    seal = proof("inbox-v1", owner_stamp(sub, directory), key, payload)
    delivery = dict(source="MICROSOFT_GRAPH", tenant_id=sub.tenant_id, project_id=sub.project_id,
                    subscription_id=sid, payload={**payload, "seal": seal}, idempotency_key=key)
    if sub.lifecycle_status != "subscriptionRemoved":
        statement = insert(IntegrationEvent).values(**delivery, status="PENDING")
        inserted = await db.scalar(statement.on_conflict_do_nothing(
            index_elements=["idempotency_key"]).returning(IntegrationEvent.id))
        if inserted:
            return
    # Exact retries only, including a retried removal after the worker has applied it.
    require(await db.scalar(select(IntegrationEvent.id).filter_by(**delivery)))


async def apply_notification(db, event):
    require(enabled() and isinstance(event.payload, dict) and event.subscription_id and event.project_id)
    payload = dict(event.payload)
    seal = payload.pop("seal", None)
    require(isinstance(seal, str) and seal.isascii())
    sub, directory, _ = await ownership(db, event.subscription_id, worker=True)
    require(sub.tenant_id == event.tenant_id and sub.project_id == event.project_id)
    require(hmac.compare_digest(seal, proof("inbox-v1", owner_stamp(sub, directory), event.idempotency_key, payload)))
    require(sub.lifecycle_status != "subscriptionRemoved")
    kind = payload["kind"]
    if kind in ("subscriptionRemoved", "missed", "reauthorizationRequired"):
        # A notification never renews, deletes or reactivates a subscription.
        if kind == "subscriptionRemoved" or sub.lifecycle_status == "active":
            sub.lifecycle_status = kind
        entity, entity_id = "MicrosoftSubscription", sub.id
    else:
        mapping = await target(db, sub, ref=payload["mapping"])
        require(payload["target"] == stamp(mapping))
        entity, entity_id = "QualityEvent", mapping.internal_entity_id
    db.add(AuditEvent(tenant_id=sub.tenant_id, project_id=sub.project_id, entity_type=entity,
                      entity_id=entity_id, actor_id=sub.audit_actor_id, action="MS_GRAPH_WEBHOOK",
                      new_value={"kind": kind}))
