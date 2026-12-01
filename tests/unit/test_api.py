import base64
import hmac
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from tests.agent_tokens import TEST_AGENT_SECRET, agent_headers
from vingo_agent.api.app import create_app

OWNER = uuid4()


@pytest.fixture
def headers():
    return agent_headers(OWNER)


def client() -> TestClient:
    return TestClient(create_app())


def test_health_returns200():
    assert client().get("/health").json() == {"status": "ok"}


def test_createConversation_returns401_withoutAgentToken():
    assert client().post("/internal/v1/conversations").status_code == 401


@pytest.mark.parametrize("failure", ["signature", "expired", "audience", "alg_none"])
def test_createConversation_returns401_withInvalidAgentToken(failure, monkeypatch):
    from vingo_agent.api import agent_token

    secret = TEST_AGENT_SECRET
    if failure == "signature":
        secret += "-other"
    with monkeypatch.context() as signing:
        if failure == "audience":
            signing.setattr(agent_token, "AUDIENCE", "another-service")
        if failure == "expired":
            now = agent_token.time.time()
            signing.setattr(agent_token.time, "time", lambda: now - 331)
        token = agent_token.issue_agent_token(secret, OWNER, "BUYER", uuid4())
    if failure == "alg_none":
        _, payload, _ = token.split(".")
        unsigned = "eyJhbGciOiJub25lIn0." + payload
        signature = base64.urlsafe_b64encode(hmac.digest(secret.encode(), unsigned.encode(), "sha256"))
        token = unsigned + "." + signature.rstrip(b"=").decode()
    assert client().post("/internal/v1/conversations", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_createConversation_returns401_withoutConfiguredSecret(headers, monkeypatch):
    monkeypatch.setenv("AGENT_TOKEN_SECRET", "")
    assert client().post("/internal/v1/conversations", headers=headers).status_code == 401


def test_createConversation_returns403_withUnknownRole():
    headers = agent_headers(OWNER, "ROOT")
    assert client().post("/internal/v1/conversations", headers=headers).status_code == 403


def test_createConversation_returns201_withAuthenticatedOwner(monkeypatch, headers):
    from unittest.mock import AsyncMock

    from vingo_agent.api.routes import repo

    conversation_id = uuid4()
    create = AsyncMock(return_value={"id": conversation_id, "role": "BUYER"})
    monkeypatch.setattr(repo, "create_conversation", create)
    response = client().post("/internal/v1/conversations", headers=headers)
    assert response.status_code == 201
    assert response.json() == {"conversation_id": str(conversation_id), "role": "BUYER"}
    assert create.call_args.args[0] == OWNER


def test_sendMessage_returns422_withExtraField(headers):
    body = {"command_id": str(uuid4()), "text": "xin chào", "user_id": "x"}
    response = client().post(f"/internal/v1/conversations/{uuid4()}/messages", headers=headers, json=body)
    assert response.status_code == 422
