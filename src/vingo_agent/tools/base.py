"""Phần chung cho mọi tool (V2.3 mục 4.1): deps của turn, envelope, lỗi, kiểm Ref."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from vingo_agent.api.auth import Principal
from vingo_agent.clients.backend import BackendClient
from vingo_agent.persistence import repositories
from vingo_agent.schemas.chat import EventDraft, PricingDraft, ShowtimeDraft, VenueDraft, VisibleAction

ResourceType = Literal[
    "EVENT",
    "SHOWTIME",
    "ZONE",
    "SEAT",
    "ORDER",
    "TICKET",
    "VENUE",
    "LAYOUT",
    "ACTION",
    "PRICE_TIER",
    "OVERVIEW",
    "UPLOAD",
]


class ToolError(Exception):
    """Lỗi trả về cho model dưới dạng envelope `ok=false`, không phải exception lộ ra ngoài."""

    def __init__(
        self, code: str, retryable: bool = False, *, http_status: int | None = None, message: str | None = None
    ) -> None:
        super().__init__(code)
        self.code = code
        self.retryable = retryable
        self.http_status = http_status
        self.message = message


@dataclass
class TurnDeps:
    """Deps PydanticAI truyền vào mọi tool trong một turn."""

    principal: Principal
    conversation_id: UUID
    turn_id: UUID
    backend: BackendClient
    visible_action: VisibleAction | None = None
    tool_calls: int = 0
    proposals_created: int = 0
    blocks: list[BaseModel] = field(default_factory=list)
    notices: list[dict[str, str]] = field(default_factory=list)
    admin_ticket_codes: dict[UUID, str] = field(default_factory=dict)
    zone_price_preview: tuple[str, list[dict], str | None, dict] | None = None
    venue_draft: VenueDraft | None = None
    event_draft: EventDraft | None = None
    showtime_draft: ShowtimeDraft | None = None
    pricing_draft: PricingDraft | None = None
    message_upload_ids: tuple[UUID, ...] = ()


class ToolArgs(BaseModel):
    """Base cho input tool: cấm field lạ, kiểu chặt (bool không thay int)."""

    model_config = ConfigDict(extra="forbid", strict=True)


def ok(operation: str, data: dict[str, Any], *, truncated: bool = False, observed_at: datetime) -> dict[str, Any]:
    return {
        "ok": True,
        "data": data,
        "meta": {"operation": operation, "observed_at": observed_at.isoformat(), "truncated": truncated},
    }


def fail(operation: str, error: ToolError) -> dict[str, Any]:
    details: dict[str, Any] = {"code": error.code, "retryable": error.retryable}
    if error.message is not None:
        details["message"] = error.message
    return {
        "ok": False,
        "error": details,
        "meta": {"operation": operation},
    }


async def require_ref(deps: TurnDeps, resource_type: ResourceType, resource_id: UUID) -> None:
    """G5: ID phải đã xuất hiện trong hội thoại (resource_ref), đúng loại. Sai → INVALID_REFERENCE."""
    if not await repositories.has_ref(deps.conversation_id, resource_type, resource_id):
        raise ToolError("INVALID_REFERENCE")


async def record_refs(deps: TurnDeps, resource_type: ResourceType, ids: list[UUID]) -> None:
    """Ghi Ref từ kết quả tool đã lọc, UI selection hoặc kết quả thực thi."""
    await repositories.add_refs(deps.conversation_id, resource_type, ids)


async def record_ref_codes(deps: TurnDeps, resource_type: ResourceType, codes: dict[UUID, str]) -> None:
    """Gắn mã hiển thị cho Ref vừa ghi (mã đơn từ list_my_orders) để tool nhận mã thay UUID."""
    await repositories.set_ref_codes(
        deps.conversation_id, resource_type, {key: code.upper() for key, code in codes.items()}
    )


# Model hay chép sai UUID 36 ký tự; mã đơn ngắn (EV0001) thì không. UUID vẫn nhận cho đơn user chọn trên web.
OrderRef = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=36),
    Field(description="Mã đơn (ví dụ EV0001) lấy từ list_my_orders; đơn user chọn trên web thì dùng order_id."),
]


ORDER_CODE_LOOKUP_PAGES = 5


async def _find_own_order(deps: TurnDeps, code: str) -> UUID | None:
    """Tìm mã đơn trong đơn của chính user (listMyOrders) rồi ghi Ref; chỉ dùng khi mã chưa có trong hội thoại."""
    cursor = None
    for _ in range(ORDER_CODE_LOOKUP_PAGES):
        raw = await deps.backend.read("listMyOrders", query={"limit": 20} | ({"cursor": cursor} if cursor else {}))
        if not isinstance(raw, dict) or not isinstance(raw.get("data"), list):
            raise ToolError("INVALID_TOOL_RESULT")
        for item in raw["data"]:
            if isinstance(item, dict) and isinstance(item.get("code"), str) and item["code"].upper() == code:
                try:
                    order_id = UUID(str(item["id"]))
                except (KeyError, ValueError):
                    raise ToolError("INVALID_TOOL_RESULT") from None
                await record_refs(deps, "ORDER", [order_id])
                await record_ref_codes(deps, "ORDER", {order_id: code})
                return order_id
        cursor = raw.get("next_cursor")
        if not cursor:
            return None
    return None


async def resolve_order(deps: TurnDeps, order: str) -> UUID:
    """Mã đơn → order_id. Mã chưa có Ref thì tìm trong đơn của chính user (backend chỉ trả đơn của user này),
    nên ID vẫn có nguồn trong hội thoại. Chuỗi UUID giữ nguyên; caller vẫn gọi require_ref (G5)."""
    try:
        return UUID(order)
    except ValueError:
        code = order.upper()
    order_id = await repositories.find_ref_by_code(deps.conversation_id, "ORDER", code)
    if order_id is None:
        order_id = await _find_own_order(deps, code)
    if order_id is None:
        raise ToolError("INVALID_REFERENCE")
    return order_id
