import pytest
from app.core.config import Settings
from pydantic import ValidationError

def test_production_mock_ai_provider_rejected():
    """Verify that APPLICATION_ENV=production + AI_PROVIDER=mock throws a ValidationError during init."""
    with pytest.raises(ValidationError) as excinfo:
        Settings(_env_file=None, APPLICATION_ENV="production", AI_PROVIDER="mock")

    assert "Mock AI Provider is not allowed in production" in str(excinfo.value)
