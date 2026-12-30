from typing import Any

from app.models.quality import QualityEvent
from app.repositories.base import BaseRepository
from app.services.access_policy import deny


class QualityEventRepository(BaseRepository[QualityEvent, Any, Any]):
    """Object lookups require both boundaries. Actor predicates live in access_policy."""
    def __init__(self):
        super().__init__(QualityEvent)

    def _apply_scoping(self, query, tenant_id=None, project_id=None):
        if not tenant_id or not project_id:
            deny()
        return super()._apply_scoping(query, tenant_id, project_id)
