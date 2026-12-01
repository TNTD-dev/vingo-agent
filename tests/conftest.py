import pytest

from tests.agent_tokens import TEST_AGENT_SECRET
from vingo_agent.config import get_settings


@pytest.fixture(autouse=True)
def _settings(monkeypatch):
    monkeypatch.setenv("AGENT_TOKEN_SECRET", TEST_AGENT_SECRET)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
