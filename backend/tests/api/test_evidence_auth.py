import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
import io
from app.models.quality import Evidence
from app.services.audit_service import AuditService

@pytest.mark.asyncio
async def test_evidence_cross_tenant_project_isolation(client: AsyncClient, db_session: AsyncSession, setup_ai_test_data):
    """Test accessing evidence across projects/tenants."""
    data = setup_ai_test_data
    headers = {"Authorization": f"Bearer dev_{data['user'].id}"}
    
    # User A tries to upload to Project B (which they are not in)
    fake_pdf = b"%PDF-1.4\n%..."
    files = {'file': ('fake.pdf', io.BytesIO(fake_pdf), 'application/pdf')}
    data_payload = {'title': 'Isolation Test'}
    
    # Try a non-accessible project ID
    bad_project_id = "00000000-0000-0000-0000-000000000000"
    
    response = await client.post(
        f"/api/v1/projects/{bad_project_id}/quality-events/{data['event'].id}/evidence",
        headers=headers,
        data=data_payload,
        files=files
    )
    
    assert response.status_code == 403
    assert "Project access denied" in response.text

@pytest.mark.asyncio
async def test_evidence_unauthorized_download_delete(client: AsyncClient, db_session: AsyncSession, setup_ai_test_data):
    """Test downloading/deleting evidence without permissions."""
    data = setup_ai_test_data
    # Set headers with NO permissions by overriding
    headers = {"Authorization": f"Bearer dev_{data['user'].id}"}
    
    # Upload one first using valid permissions
    fake_pdf = b"%PDF-1.4\n%..."
    files = {'file': ('fake.pdf', io.BytesIO(fake_pdf), 'application/pdf')}
    data_payload = {'title': 'To Delete'}
    
    response = await client.post(
        f"/api/v1/projects/{data['project'].id}/quality-events/{data['event'].id}/evidence",
        headers=headers,
        data=data_payload,
        files=files
    )
    assert response.status_code == 201
    evidence_id = response.json()["id"]
    
    # Demote the persisted project role. Display lists cannot revoke or grant authority.
    from sqlalchemy import update
    from app.models.core import ProjectMember
    await db_session.execute(update(ProjectMember).filter_by(
        project_id=data["project"].id, user_id=data["user"].id
    ).values(role="Frontline Employee"))
    await db_session.commit()

    # Try to delete
    del_response = await client.delete(
        f"/api/v1/projects/{data['project'].id}/quality-events/{data['event'].id}/evidence/{evidence_id}",
        headers=headers
    )
    assert del_response.status_code == 403
    
    # Try download (should succeed because they have VIEW)
    dl_response = await client.get(
        f"/api/v1/projects/{data['project'].id}/quality-events/{data['event'].id}/evidence/{evidence_id}/download",
        headers=headers
    )
    assert dl_response.status_code == 200
    assert "X-Amz-Signature" in dl_response.json()["download_url"]
    

@pytest.mark.asyncio
async def test_evidence_audit_history_preserved(client: AsyncClient, db_session: AsyncSession, setup_ai_test_data):
    """Verify audit history is preserved after evidence is deleted."""
    data = setup_ai_test_data
    headers = {"Authorization": f"Bearer dev_{data['user'].id}"}
    
    # Upload
    fake_pdf = b"%PDF-1.4\n%..."
    files = {'file': ('audit.pdf', io.BytesIO(fake_pdf), 'application/pdf')}
    data_payload = {'title': 'Audit Delete Test'}
    
    response = await client.post(
        f"/api/v1/projects/{data['project'].id}/quality-events/{data['event'].id}/evidence",
        headers=headers,
        data=data_payload,
        files=files
    )
    assert response.status_code == 201
    evidence_id = response.json()["id"]
    
    # Delete
    del_response = await client.delete(
        f"/api/v1/projects/{data['project'].id}/quality-events/{data['event'].id}/evidence/{evidence_id}",
        headers=headers
    )
    assert del_response.status_code == 204
    
    # Check Audit DB directly
    from app.models.integration import AuditEvent
    from sqlalchemy import select
    stmt = select(AuditEvent).where(AuditEvent.entity_id == evidence_id)
    result = await db_session.execute(stmt)
    logs = result.scalars().all()
    
    from app.models.quality import Evidence

    assert sorted(log.action for log in logs) == ["CREATE", "SOFT_DELETE"]
    deleted = next(log for log in logs if log.action == "SOFT_DELETE")
    assert deleted.old_value["status"] == "active"
    assert deleted.new_value["status"] == "soft_deleted"
    row = await db_session.get(Evidence, evidence_id, populate_existing=True)
    assert row.soft_deleted_at is not None
    assert row.soft_deleted_by == deleted.actor_id == data["user"].id
