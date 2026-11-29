"""G1 Auth (V2.3 mục 5.1): kiểm agent token do backend ký."""

from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, HTTPException, status

from vingo_agent.api.agent_token import verify_agent_token
from vingo_agent.config import Settings, get_settings
from vingo_agent.observability.logging import denied
from vingo_agent.schemas.chat import Role


@dataclass(frozen=True, slots=True)
class Principal:
    user_id: UUID
    role: Role
    agent_token: str  # Không log, không lưu.

    def __repr__(self) -> str:
        return f"Principal(user_id={self.user_id}, role={self.role})"


def get_principal(
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[list[str] | None, Header()] = None,
) -> Principal:
    try:
        if not authorization or len(authorization) != 1 or not authorization[0].lower().startswith("bearer "):
            raise ValueError
        token = authorization[0][7:]
        claims = verify_agent_token(settings.agent_token_secret, token)
    except ValueError:
        denied("UNAUTHORIZED")
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "UNAUTHORIZED") from None
    try:
        role = Role(claims.role)
    except ValueError:
        denied("FORBIDDEN")
        raise HTTPException(status.HTTP_403_FORBIDDEN, "FORBIDDEN") from None
    return Principal(claims.user_id, role, token)


CurrentPrincipal = Annotated[Principal, Depends(get_principal)]
