from uuid import UUID, uuid4

from vingo_agent.api.agent_token import issue_agent_token

TEST_AGENT_SECRET = "test-agent-secret-with-at-least-32-bytes"


def agent_headers(user_id: UUID, role: str = "BUYER") -> dict[str, str]:
    token = issue_agent_token(TEST_AGENT_SECRET, user_id, role, uuid4())
    return {"Authorization": f"Bearer {token}"}
