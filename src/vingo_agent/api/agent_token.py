"""Định dạng agent token HS256 dùng chung với backend."""

import base64
import binascii
import hmac
import json
import re
import time
from dataclasses import dataclass
from uuid import UUID

ISSUER = "vingo-backend"
AUDIENCE = "vingo-agent"
TTL = 300
SKEW = 30
TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")


@dataclass(frozen=True, slots=True)
class Claims:
    user_id: UUID
    role: str
    session_id: UUID


def _encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _decode_json(segment: str) -> dict:
    data = json.loads(base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4)).decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Agent token không hợp lệ")
    return data


def _key(secret: str) -> bytes:
    key = secret.encode("utf-8")
    if not secret.strip() or len(key) < 32:
        raise ValueError("Thiếu secret agent token")
    return key


def verify_agent_token(secret: str, token: str) -> Claims:
    key = _key(secret)
    invalid = "Agent token không hợp lệ"
    if len(token) > 4096 or not TOKEN_PATTERN.fullmatch(token):
        raise ValueError(invalid)
    header, payload, signature = token.split(".")
    expected = _encode(hmac.digest(key, f"{header}.{payload}".encode("ascii"), "sha256"))
    if not hmac.compare_digest(expected, signature):
        raise ValueError(invalid)
    try:
        if _decode_json(header).get("alg") != "HS256":
            raise ValueError(invalid)
        data = _decode_json(payload)
        issued, expires = data["iat"], data["exp"]
        now = int(time.time())
        if (
            data.get("iss") != ISSUER
            or data.get("aud") != AUDIENCE
            or type(issued) is not int
            or type(expires) is not int
            or issued > now + SKEW
            or expires != issued + TTL
            or expires <= now - SKEW
            or not all(isinstance(data.get(key), str) for key in ("sub", "sid", "role"))
        ):
            raise ValueError(invalid)
        return Claims(UUID(data["sub"]), data["role"], UUID(data["sid"]))
    except (ValueError, KeyError, binascii.Error, RecursionError):
        raise ValueError(invalid) from None


def issue_agent_token(secret: str, user_id: UUID | str, role: str, session_id: UUID | str) -> str:
    """Ký token cho eval gọi thẳng agent bằng phiên của fixture."""
    key = _key(secret)
    now = int(time.time())
    header = _encode(b'{"alg":"HS256","typ":"JWT"}')
    payload = _encode(
        json.dumps(
            {
                "iss": ISSUER,
                "aud": AUDIENCE,
                "sub": str(user_id),
                "role": role,
                "sid": str(session_id),
                "iat": now,
                "exp": now + TTL,
            },
            separators=(",", ":"),
        ).encode("utf-8")
    )
    unsigned = f"{header}.{payload}"
    return f"{unsigned}.{_encode(hmac.digest(key, unsigned.encode('ascii'), 'sha256'))}"
