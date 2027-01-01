import json

from fastapi import APIRouter, Request, Response, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.services.graph_inbox import enabled, enqueue

router = APIRouter(prefix="/integrations/microsoft", tags=["microsoft-integrations"])


async def challenge(request):
    values = request.state.graph_challenges
    if (len(values) != 1 or not values[0].strip() or not values[0].isprintable()
            or len(values[0]) > 8192 or await request.body()):
        raise HTTPException(400, "Invalid challenge")
    return Response(values[0], media_type="text/plain", headers={"Cache-Control":"no-store",
                                                               "X-Content-Type-Options":"nosniff"})


@router.get("/webhooks")
async def validate_webhook(request: Request):
    """Compatibility challenge only. Microsoft Graph itself validates by POST."""
    return await challenge(request)


def unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError()
    return result


@router.post("/webhooks")
async def handle_webhook(request: Request, db: AsyncSession = Depends(get_db)):
    if request.state.graph_challenges:
        return await challenge(request)
    try:
        body = json.loads(await request.body(), object_pairs_hook=unique_fields)
    except (ValueError, RecursionError):
        raise HTTPException(400, "Invalid JSON payload") from None
    if not enabled():
        raise HTTPException(403, "Delivery unavailable")
    items = body.get("value") if isinstance(body, dict) else None
    if (not isinstance(items, list) or not 1 <= len(items) <= 1000
            or "validationTokens" in body):
        raise HTTPException(400, "Invalid notification batch")
    try:
        for item in items:
            await enqueue(db, item)
        await db.commit()
    except (ValueError, TypeError):
        await db.rollback()
        raise HTTPException(403, "Delivery unavailable") from None
    except Exception:
        await db.rollback()
        raise HTTPException(503, "Delivery unavailable") from None
    return Response(status_code=202)
