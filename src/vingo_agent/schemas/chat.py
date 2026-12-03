"""Request/response của API nội bộ /internal/v1 (V2.3 mục 7.1). Backend module `chat` proxy 1-1 sang đây."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import (
    AnyHttpUrl,
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

WireUUID = Annotated[UUID, BeforeValidator(lambda value: UUID(value) if isinstance(value, str) else value)]


class Role(StrEnum):
    BUYER = "BUYER"
    ADMIN = "ADMIN"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class SelectionType(StrEnum):
    EVENT = "EVENT"
    SHOWTIME = "SHOWTIME"
    ZONE = "ZONE"
    SEATS = "SEATS"
    ORDER = "ORDER"
    TICKET = "TICKET"


class Selection(Strict):
    type: Annotated[
        SelectionType, BeforeValidator(lambda value: SelectionType(value) if isinstance(value, str) else value)
    ]
    ids: list[WireUUID] = Field(min_length=1, max_length=200)


class SelectionLine(Strict):
    zone_id: WireUUID
    seat_ids: list[WireUUID] | None = Field(default=None, min_length=1, max_length=20)
    quantity: int | None = Field(default=None, ge=1, le=20)

    @model_validator(mode="after")
    def validate_choice(self):
        if (self.seat_ids is None) == (self.quantity is None) or {"seat_ids", "quantity"} <= self.model_fields_set:
            raise ValueError("Mỗi khu cần đúng một danh sách ghế hoặc số vé đứng")
        if self.seat_ids and len(set(self.seat_ids)) != len(self.seat_ids):
            raise ValueError("Ghế trong khu bị trùng")
        return self


class VisibleAction(Strict):
    """Thẻ ConfirmAction đang hiện trên web; điều kiện để confirm/reject bằng tin nhắn (V2.3 mục 4.5)."""

    action_id: WireUUID
    version: int = Field(ge=1)


LayoutType = Literal["FOOTBALL", "CONCERT"]
VenueName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
VenueCity = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class VenueDraft(Strict):
    name: VenueName
    address: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    city: VenueCity
    district: str | None = Field(default=None, max_length=100)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    layout_name: VenueName
    layout_type: LayoutType
    seat_map_types: list[LayoutType] | None = Field(default=None, max_length=3)


EventCategory = Literal["FOOTBALL", "CONCERT"]
TicketLimit = Annotated[int, Field(ge=1, le=20)]
TierColor = Annotated[str, Field(pattern=r"^#[0-9A-Fa-f]{6}$")]
PositiveTicketPrice = Annotated[int, Field(gt=0, le=4_611_686_018_427_387)]
WireTime = Annotated[
    AwareDatetime, BeforeValidator(lambda value: datetime.fromisoformat(value) if isinstance(value, str) else value)
]
WireURL = Annotated[AnyHttpUrl, BeforeValidator(lambda value: AnyHttpUrl(value) if isinstance(value, str) else value)]


class EventDraft(Strict):
    category: EventCategory
    title: VenueName
    description: str | None = Field(default=None, max_length=2000)
    home_team: str | None = None
    away_team: str | None = None
    league: str | None = None
    round: str | None = None
    seat_layout_id: WireUUID
    max_tickets_per_order: TicketLimit | None = None
    poster_mobile_url: WireURL | None = None
    poster_desktop_url: WireURL | None = None

    @model_validator(mode="after")
    def require_football_teams(self):
        if self.category == "FOOTBALL" and not all(team and team.strip() for team in (self.home_team, self.away_team)):
            raise ValueError("Cần đội nhà và đội khách")
        return self


class ShowtimeDraft(Strict):
    event_id: WireUUID
    starts_at: WireTime
    ends_at: WireTime
    sale_opens_at: WireTime
    sale_closes_at: WireTime

    @model_validator(mode="after")
    def validate_order(self):
        if not self.sale_opens_at < self.sale_closes_at <= self.starts_at < self.ends_at:
            raise ValueError("Thứ tự giờ mở bán, đóng bán, bắt đầu và kết thúc không hợp lệ")
        return self


class PricingTier(Strict):
    name: VenueName
    price: PositiveTicketPrice
    color: TierColor | None = None


class PricingTierDraft(PricingTier):
    price_tier_id: WireUUID | None = None


class PricingZoneDraft(Strict):
    zone_id: WireUUID
    tier_name: VenueName | None


class PricingDraft(Strict):
    event_id: WireUUID
    tiers: list[PricingTierDraft]
    zones: list[PricingZoneDraft]

    @model_validator(mode="after")
    def validate_assignments(self):
        names = {tier.name for tier in self.tiers}
        ids = [tier.price_tier_id for tier in self.tiers if tier.price_tier_id is not None]
        if len(names) != len(self.tiers) or len(ids) != len(set(ids)):
            raise ValueError("Hạng vé bị trùng")
        if len({zone.zone_id for zone in self.zones}) != len(self.zones):
            raise ValueError("Khu bị trùng")
        if any(zone.tier_name is not None and zone.tier_name not in names for zone in self.zones):
            raise ValueError("Khu phải dùng hạng vé có trong form")
        return self


class SendMessageRequest(Strict):
    command_id: WireUUID
    text: str
    selection: Selection | None = None
    selection_lines: list[SelectionLine] | None = Field(default=None, min_length=1, max_length=10)
    visible_action: VisibleAction | None = None
    upload_ids: list[WireUUID] = Field(default_factory=list, max_length=4, exclude_if=lambda ids: not ids)

    venue_draft: VenueDraft | None = Field(default=None, exclude_if=lambda draft: draft is None)

    event_draft: EventDraft | None = Field(default=None, exclude_if=lambda draft: draft is None)
    showtime_draft: ShowtimeDraft | None = Field(default=None, exclude_if=lambda draft: draft is None)
    pricing_draft: PricingDraft | None = Field(default=None, exclude_if=lambda draft: draft is None)

    @model_validator(mode="after")
    def validate_selection(self):
        if self.selection_lines:
            if self.selection is not None:
                raise ValueError("Chỉ được gửi selection hoặc selection_lines")
            if len({line.zone_id for line in self.selection_lines}) != len(self.selection_lines):
                raise ValueError("Khu được chọn bị trùng")
        return self

    @model_validator(mode="after")
    def allow_one_draft(self):
        if (
            sum(
                draft is not None
                for draft in (self.venue_draft, self.event_draft, self.showtime_draft, self.pricing_draft)
            )
            > 1
        ):
            raise ValueError("Mỗi tin nhắn chỉ được gửi một form")
        return self


class Buyer(Strict):
    """Form người mua trên thẻ thanh toán. Không lưu, không đưa vào model."""

    full_name: str = Field(min_length=1, max_length=200)
    email: str = Field(min_length=3, max_length=320)
    phone: str = Field(min_length=6, max_length=20)


class ConfirmRequest(Strict):
    command_id: WireUUID
    version: int = Field(ge=1)
    buyer: Buyer | None = None
    confirm_phrase: str | None = None


class RejectRequest(Strict):
    command_id: WireUUID
    version: int = Field(ge=1)


class CreateConversationResponse(BaseModel):
    conversation_id: WireUUID
    role: Role


class TurnState(StrEnum):
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    AWAITING_CONFIRMATION = "AWAITING_CONFIRMATION"
    FAILED = "FAILED"


class TurnView(BaseModel):
    turn_id: WireUUID
    state: TurnState
    text: str | None = None
    blocks: list[dict[str, Any]] = []


class ConversationView(BaseModel):
    conversation_id: WireUUID
    role: Role
    messages: list[dict[str, Any]]
    pending_action: dict[str, Any] | None = None


class RejectResponse(BaseModel):
    state: str
