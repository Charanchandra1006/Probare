import re
from collections import Counter
from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.api.deps.auth import require_permissions
from app.core.database import get_db
from app.models.calibration import (
    CalibrationCase,
    CalibrationEvaluation,
    CalibrationParticipant,
    CalibrationSession,
    CalibrationVariance,
)
from app.models.core import ProjectMember, User
from app.models.quality import QualityEvent
from app.schemas.auth import AuthContext
from app.services.access_policy import PROJECT, scoped_event
from app.services.audit_service import AuditService

router = APIRouter(prefix="/projects/{project_id}/calibrations", tags=["Calibrations"])

_CAL_CODE_PATTERN = re.compile(r"^CAL-(\d+)$", re.IGNORECASE)


class CalibrationCreateRequest(BaseModel):
    title: str = Field(..., max_length=255)
    processArea: str = Field("Payment Verification", min_length=1, max_length=36)
    sampleCaseId: Optional[str] = None
    scheduledDate: Optional[str] = None
    participantIds: Optional[List[str]] = None


class CalibrationScoreRequest(BaseModel):
    score: float = Field(..., ge=0, le=100)
    notes: Optional[str] = None


class CalibrationConsensusRequest(BaseModel):
    decisionRationale: str


def _format_session_code(s: CalibrationSession) -> str:
    return s.session_code or f"CAL-{str(s.id)[:5].upper()}"


async def next_calibration_code(db: AsyncSession) -> str:
    """Return next sequential readable calibration code (CAL-10001, CAL-10002, ...)."""
    # Reserve one number and return its predecessor to the existing label formatter.
    from sqlalchemy import text
    res = await db.execute(text("SELECT 'CAL-' || (allocate_readable_code('CAL') - 1)::text"))
    max_num = 10000
    for raw in res.scalars().all():
        if not raw:
            continue
        match = _CAL_CODE_PATTERN.match(str(raw).strip())
        if match:
            max_num = max(max_num, int(match.group(1)))
    return f"CAL-{max_num + 1}"


async def _roster(db, tenant, project):
    rows = (await db.execute(
        select(User.id, User.name, ProjectMember.role).join(ProjectMember, ProjectMember.user_id == User.id)
        .where(ProjectMember.project_id == project, User.tenant_id == tenant, User.disabled.is_(False))
        .order_by(User.id).with_for_update(read=True)
    )).all()
    counts = Counter(row.id for row in rows)
    return {row.id: row for row in rows if counts[row.id] == 1 and row.role in PROJECT["CALIBRATE"]}


def _facilitates(session, auth):
    return session.facilitator_id == auth.qems_user_id and auth.roles[0] in PROJECT["MANAGE_CALIBRATION"]


async def _session(db, auth, project, sid, *, facilitator=False):
    session = await db.scalar(select(CalibrationSession).filter_by(
        tenant_id=auth.qems_tenant_id, project_id=project, id=sid
    ).with_for_update().execution_options(populate_existing=True))
    if not session or not session.facilitator_id:
        raise HTTPException(404, "Calibration session not found")
    if facilitator and not _facilitates(session, auth):
        raise HTTPException(403, "Assigned facilitator required")
    return session


async def _review(db, session, roster):
    """One case and one complete, unambiguous roster. Never shrink quorum on revocation."""
    scope = dict(tenant_id=session.tenant_id, project_id=session.project_id)
    cases = (await db.scalars(select(CalibrationCase).filter_by(**scope, session_id=session.id))).all()
    parts = (await db.scalars(select(CalibrationParticipant).filter_by(**scope, session_id=session.id)
                              .order_by(CalibrationParticipant.id))).all()
    if (len(cases) != 1 or not parts or len({p.user_id for p in parts}) != len(parts)
            or any(p.user_id not in roster for p in parts)):
        return None
    case = cases[0]
    sample = None
    if case.quality_event_id != "GENERAL":
        sample = await db.scalar(select(QualityEvent).filter_by(**scope, id=case.quality_event_id))
        if not sample:
            return None
    evaluations = (await db.scalars(select(CalibrationEvaluation).filter_by(**scope, case_id=case.id))).all()
    scores = {e.participant_id: e for e in evaluations}
    if len(scores) != len(evaluations) or not set(scores) <= {p.id for p in parts}:
        return None
    ready = all(p.id in scores and scores[p.id].submitted and scores[p.id].score is not None
                and 0 <= scores[p.id].score <= 100 for p in parts)
    return case, sample, parts, scores, ready


async def _serialize(db, session, auth, roster):
    review = await _review(db, session, roster)
    if not review:
        return None
    case, sample, parts, scores, ready = review
    manage = _facilitates(session, auth)
    if not manage and not any(p.user_id == auth.qems_user_id for p in parts):
        return None
    revealed = bool(session.revealed_at and session.status == "Completed" and ready)
    variance = None
    if revealed:
        variance = await db.scalar(select(CalibrationVariance).filter_by(
            tenant_id=session.tenant_id, project_id=session.project_id, case_id=case.id))
        if not variance:
            return None
    people = []
    for part in parts:
        member = roster[part.user_id]
        ev = scores.get(part.id)
        submitted = bool(ev and ev.submitted)
        visible = submitted and (revealed or part.user_id == auth.qems_user_id)
        people.append(dict(id=part.user_id, name=member.name, role=member.role, submitted=submitted,
                           score=ev.score if visible else None, notes=(ev.notes or "") if visible else ""))
    return dict(id=session.id, sessionCode=_format_session_code(session), title=session.title,
                processArea=session.process_id, scheduledDate=session.scheduled_date.strftime("%Y-%m-%d"),
                status=session.status, sampleCaseId=case.quality_event_id,
                sampleCaseNumber=sample.event_number if sample else "", sampleCaseTitle=sample.title if sample else "",
                finalCalibratedScore=variance.final_calibrated_score if variance else None,
                scoreVariance=variance.score_variance if variance else None,
                decisionRationale=variance.decision_rationale if variance else None,
                participants=people, canFacilitate=manage, readyToReveal=ready and not revealed,
                revealed=revealed)


async def _audit(db, auth, session, action):
    await AuditService().record_action(db, entity_type="CalibrationSession", entity_id=session.id,
        action=action, actor_id=auth.qems_user_id, tenant_id=session.tenant_id, project_id=session.project_id)


@router.get("")
async def list_calibrations(project_id: str, auth: AuthContext = Depends(require_permissions(["CALIBRATE"])),
                            db: AsyncSession = Depends(get_db)):
    tenant, actor = auth.qems_tenant_id, auth.qems_user_id
    assigned = select(CalibrationParticipant.session_id).filter_by(
        tenant_id=tenant, project_id=project_id, user_id=actor)
    sessions = (await db.scalars(select(CalibrationSession).filter_by(tenant_id=tenant, project_id=project_id)
                .where(CalibrationSession.facilitator_id.is_not(None),
                       (CalibrationSession.facilitator_id == actor) | CalibrationSession.id.in_(assigned))
                .order_by(CalibrationSession.created_at.desc(), CalibrationSession.id)
                .with_for_update(read=True))).all()
    roster = await _roster(db, tenant, project_id)
    results = []
    for session in sessions:
        view = await _serialize(db, session, auth, roster)
        if view:
            results.append(view)
    return results


@router.post("", status_code=201)
async def create_calibration(project_id: str, body: CalibrationCreateRequest,
                             auth: AuthContext = Depends(require_permissions(["MANAGE_CALIBRATION"])),
                             db: AsyncSession = Depends(get_db)):
    try:
        scheduled = datetime.fromisoformat(body.scheduledDate) if body.scheduledDate else datetime.now(timezone.utc)
    except ValueError:
        raise HTTPException(422, "Invalid scheduled date") from None
    scope = dict(tenant_id=auth.qems_tenant_id, project_id=project_id)
    roster = await _roster(db, auth.qems_tenant_id, project_id)
    ids = body.participantIds
    if ids is None:
        ids = [uid for uid, row in roster.items() if row.role != "Quality Governance"]
    if not ids or len(set(ids)) != len(ids) or not set(ids) <= roster.keys():
        raise HTTPException(422, "Select eligible project evaluators")
    if body.sampleCaseId and body.sampleCaseId != "GENERAL":
        await scoped_event(db, auth, project_id, body.sampleCaseId)
    session = CalibrationSession(**scope, session_code=await next_calibration_code(db),
        facilitator_id=auth.qems_user_id, title=body.title.strip() or f"{body.processArea} Blind Calibration",
        scheduled_date=scheduled if scheduled.tzinfo else scheduled.replace(tzinfo=timezone.utc),
        process_id=body.processArea, status="Scheduled")
    db.add(session)
    await db.flush()
    db.add(CalibrationCase(**scope, session_id=session.id, quality_event_id=body.sampleCaseId or "GENERAL"))
    db.add_all(CalibrationParticipant(**scope, session_id=session.id, user_id=uid) for uid in ids)
    await _audit(db, auth, session, "CREATE_CALIBRATION")
    await db.flush()
    result = await _serialize(db, session, auth, roster)
    await db.commit()
    return result


@router.post("/{session_id}/participants/{user_id}/score")
async def submit_calibration_score(project_id: str, session_id: str, user_id: str, body: CalibrationScoreRequest,
                                   auth: AuthContext = Depends(require_permissions(["CALIBRATE"])),
                                   db: AsyncSession = Depends(get_db)):
    if user_id != auth.qems_user_id:
        raise HTTPException(403, "Submit only your own score")
    session = await _session(db, auth, project_id, session_id)
    review = await _review(db, session, await _roster(db, auth.qems_tenant_id, project_id))
    if not review or not any(p.user_id == user_id for p in review[2]):
        raise HTTPException(403, "Assigned evaluator required")
    if session.revealed_at or session.status not in ("Scheduled", "In Progress"):
        raise HTTPException(409, "Scoring closed")
    case, _, parts, scores, _ = review
    part = next(p for p in parts if p.user_id == user_id)
    ev = scores.get(part.id)
    if not ev:
        ev = CalibrationEvaluation(tenant_id=session.tenant_id, project_id=project_id,
                                   participant_id=part.id, case_id=case.id)
        db.add(ev)
    ev.score, ev.notes, ev.submitted = body.score, body.notes, True
    session.status = "In Progress"
    await _audit(db, auth, session, "EDIT_SCORE" if part.id in scores else "SUBMIT_SCORE")
    await db.commit()
    return dict(session_id=session_id, status=session.status, finalCalibratedScore=None, scoreVariance=None)


@router.post("/{session_id}/reveal")
async def reveal(project_id: str, session_id: str,
                 auth: AuthContext = Depends(require_permissions(["MANAGE_CALIBRATION"])),
                 db: AsyncSession = Depends(get_db)):
    session = await _session(db, auth, project_id, session_id, facilitator=True)
    roster = await _roster(db, auth.qems_tenant_id, project_id)
    review = await _review(db, session, roster)
    if not review or not review[-1] or session.revealed_at or session.status != "In Progress":
        raise HTTPException(409, "Session is not ready to reveal")
    case, _, parts, scores, _ = review
    values = [scores[p.id].score for p in parts]
    db.add(CalibrationVariance(tenant_id=session.tenant_id, project_id=project_id, case_id=case.id,
        final_calibrated_score=round(sum(values) / len(values), 1),
        score_variance=round(max(values) - min(values), 1)))
    session.status, session.revealed_at = "Completed", datetime.now(timezone.utc)
    await _audit(db, auth, session, "REVEAL_CALIBRATION")
    await db.flush()
    result = await _serialize(db, session, auth, roster)
    await db.commit()
    return result


@router.patch("/{session_id}/consensus")
async def save_calibration_consensus(project_id: str, session_id: str, body: CalibrationConsensusRequest,
                                     auth: AuthContext = Depends(require_permissions(["MANAGE_CALIBRATION"])),
                                     db: AsyncSession = Depends(get_db)):
    session = await _session(db, auth, project_id, session_id, facilitator=True)
    review = await _review(db, session, await _roster(db, auth.qems_tenant_id, project_id))
    if not session.revealed_at or session.status != "Completed" or not review or not review[-1]:
        raise HTTPException(409, "Reveal before recording consensus")
    variance = await db.scalar(select(CalibrationVariance).filter_by(
        tenant_id=session.tenant_id, project_id=project_id, case_id=review[0].id))
    if not variance:
        raise HTTPException(409, "Benchmark unavailable")
    variance.decision_rationale = body.decisionRationale.strip()
    await _audit(db, auth, session, "CALIBRATION_CONSENSUS")
    await db.commit()
    return dict(session_id=session_id, decisionRationale=variance.decision_rationale)


@router.delete("/{session_id}", status_code=204)
async def delete_calibration(project_id: str, session_id: str,
                             auth: AuthContext = Depends(require_permissions(["MANAGE_CALIBRATION"])),
                             db: AsyncSession = Depends(get_db)):
    session = await _session(db, auth, project_id, session_id, facilitator=True)
    if session.status != "Scheduled" or session.revealed_at:
        raise HTTPException(409, "Retain submitted evaluations")
    await _audit(db, auth, session, "DELETE_CALIBRATION")
    await db.delete(session)
    await db.commit()
