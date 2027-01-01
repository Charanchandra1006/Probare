from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.api.v1.routers.audit import _resolve_audit_metadata
from app.models.integration import AuditEvent
from app.services.reporting_service import COLUMN_LABELS, DEFAULT_STANDARD_REPORTS


@pytest.mark.asyncio
async def test_resolve_audit_metadata_human_readable():
    ev_id = "e10f0357-9b47-49c6-b280-5b3f66cf48e2"
    evd_id = "38410499-a9e5-49bb-bd0b-4e7e1b56befc"
    dec_id = "356e1327-e139-4db1-b02d-34c6d43cf7b1"
    actor_id = "d72a508e-1111-2222-3333-444455556666"

    events = [
        AuditEvent(id="a1", tenant_id="t1", project_id="p1", entity_type="QualityEvent", entity_id=ev_id, action="STATUS_CHANGED", actor_id=actor_id),
        AuditEvent(id="a2", tenant_id="t1", project_id="p1", entity_type="Evidence", entity_id=evd_id, action="CREATE", actor_id=actor_id),
        AuditEvent(id="a3", tenant_id="t1", project_id="p1", entity_type="Decision", entity_id=dec_id, action="CREATE", actor_id="system"),
    ]

    db = AsyncMock()
    db.execute.side_effect = [
        SimpleNamespace(all=lambda: [(evd_id, ev_id)]),
        SimpleNamespace(all=lambda: [(dec_id, ev_id)]),
        SimpleNamespace(all=lambda: [(ev_id, "QE-10011")]),
    ]
    entity_meta = await _resolve_audit_metadata(db, events, "t1", "p1")
    assert set(entity_meta) == {(e.entity_type, e.entity_id) for e in events}
    for key, meta in entity_meta.items():
        assert meta["entity_display_id"] == "QE-10011"
        assert meta["entity_label"] == key[0]
        assert meta["event_id"] == ev_id
    assert actor_id not in str(entity_meta)


def test_default_standard_reports_have_valid_columns():
    assert len(DEFAULT_STANDARD_REPORTS) == 4
    for spec in DEFAULT_STANDARD_REPORTS:
        assert spec["name"]
        assert spec["report_type"]
        assert "event_number" in spec["columns"]
        for col in spec["columns"]:
            assert col in COLUMN_LABELS
