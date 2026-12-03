"""Payload các loại block (V2.3 mục 3.3). Block chỉ do code dựng từ kết quả tool đã lọc, model không tạo."""

from datetime import datetime
from enum import StrEnum
from typing import Literal
from uuid import UUID

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, StrictBool, StrictInt

from vingo_agent.schemas.chat import LayoutType


class EventItem(BaseModel):
    event_id: UUID
    title: str
    city_name: str | None = None
    venue_name: str | None = None
    first_starts_at: datetime | None = None
    price_from: int | None = None
    on_sale: bool | None = None
    image_url: str | None = Field(default=None, exclude_if=lambda value: value is None)
    category: Literal["FOOTBALL", "CONCERT"] | None = Field(default=None, exclude_if=lambda value: value is None)
    sale_opens_at: datetime | None = Field(default=None, exclude_if=lambda value: value is None)


class EventList(BaseModel):
    type: Literal["EventList"] = "EventList"
    items: list[EventItem]


class ShowtimeItem(BaseModel):
    showtime_id: UUID
    starts_at: datetime
    venue_name: str | None = None
    status: str
    sold_out: bool
    sale_opens_at: datetime | None = Field(default=None, exclude_if=lambda value: value is None)


class ShowtimeList(BaseModel):
    type: Literal["ShowtimeList"] = "ShowtimeList"
    items: list[ShowtimeItem]
    event_title: str | None = Field(default=None, exclude_if=lambda value: value is None)
    image_url: str | None = Field(default=None, exclude_if=lambda value: value is None)
    venue_name: str | None = Field(default=None, exclude_if=lambda value: value is None)


class Seating(StrEnum):
    STANDING = "STANDING"
    SEATED = "SEATED"


class ZoneItem(BaseModel):
    zone_id: UUID
    name: str
    seating: Seating
    price: int
    seats_left: int


class ZoneAvailability(BaseModel):
    type: Literal["ZoneAvailability"] = "ZoneAvailability"
    showtime_id: UUID
    zones: list[ZoneItem]


class SeatItem(BaseModel):
    seat_id: UUID
    row: str | None = None
    number: str | None = None
    price: int | None = None
    status: str | None = Field(default=None, exclude_if=lambda value: value is None)  # chỉ Admin thấy


class SeatMap(BaseModel):
    type: Literal["SeatMap"] = "SeatMap"
    showtime_id: UUID
    zone_id: UUID | None = Field(default=None, exclude_if=lambda value: value is None)
    available_count: int
    seats: list[SeatItem]
    quantity: int | None = Field(default=None, exclude_if=lambda value: value is None)


class OrderLine(BaseModel):
    zone: str
    row: str | None = None
    number: str | None = None
    price: int
    quantity: int = 1


class OrderSummary(BaseModel):
    type: Literal["OrderSummary"] = "OrderSummary"
    order_id: UUID
    code: str
    status: str
    event_title: str
    starts_at: datetime
    items: list[OrderLine]
    total_amount: int
    expires_at: datetime | None = None


class PaymentStatus(BaseModel):
    type: Literal["PaymentStatus"] = "PaymentStatus"
    order_id: UUID
    status: str
    amount: int
    expires_at: datetime | None = None


class PaymentLink(BaseModel):
    """Chỉ dựng từ kết quả thực thi createPayment; URL không bao giờ vào model."""

    type: Literal["PaymentLink"] = "PaymentLink"
    order_id: UUID
    payment_url: str
    expires_at: datetime


class TicketItem(BaseModel):
    ticket_id: UUID
    code: str
    status: str
    event_title: str
    starts_at: datetime
    zone: str
    row: str | None = None
    number: str | None = None


class TicketList(BaseModel):
    type: Literal["TicketList"] = "TicketList"
    items: list[TicketItem]


class StatCardAlternate(BaseModel):
    metric: str
    unit: str
    value: int | float
    series: list[dict[str, object]]


class StatCards(BaseModel):
    model_config = ConfigDict(serialize_by_alias=True)

    type: Literal["StatCards"] = "StatCards"
    metric: str
    unit: str
    from_: datetime = Field(validation_alias=AliasChoices("from", "from_"), serialization_alias="from")
    to: datetime
    timezone: str
    computed_at: datetime
    value: int | float | None = None
    series: list[dict[str, object]] | None = None
    alternates: list[StatCardAlternate] | None = Field(default=None, exclude_if=lambda value: value is None)


class AdminTableKind(StrEnum):
    ORDERS = "ORDERS"
    CHECKINS = "CHECKINS"
    AUDIT_LOGS = "AUDIT_LOGS"
    EVENTS = "EVENTS"
    VENUES = "VENUES"
    LAYOUTS = "LAYOUTS"
    TICKETS = "TICKETS"


class AdminTable(BaseModel):
    type: Literal["AdminTable"] = "AdminTable"
    kind: AdminTableKind
    columns: list[str]
    rows: list[list[object]]


class VenueFormPrefill(BaseModel):
    name: str | None = Field(default=None, exclude_if=lambda value: value is None)
    city: str | None = Field(default=None, exclude_if=lambda value: value is None)
    layout_name: str | None = Field(default=None, exclude_if=lambda value: value is None)
    layout_type: LayoutType | None = Field(default=None, exclude_if=lambda value: value is None)


class VenueForm(BaseModel):
    type: Literal["VenueForm"] = "VenueForm"
    prefill: VenueFormPrefill
    upload_ids: list[UUID]


class VenueImportVenue(BaseModel):
    venue_id: UUID | None
    name: str
    address: str
    city: str


class VenueImportIssue(BaseModel):
    reason: str
    message: str
    layer_id: str | None = Field(default=None, exclude_if=lambda value: value is None)


class VenueImportFile(BaseModel):
    role: Literal["OVERVIEW", "SEAT_LAYOUT"]
    name: str
    status: Literal["UPLOADED", "VALIDATED", "INVALID"]
    issues: list[VenueImportIssue] = Field(default_factory=list)


class VenueImportZone(BaseModel):
    code: str
    label: str
    kind: Literal["SEATED", "STANDING"]
    capacity: StrictInt = Field(ge=0)
    seat_count: StrictInt = Field(ge=0)
    svg_id: str


class VenueImportSummary(BaseModel):
    zones: int
    seats: int


class VenueImportPreview(BaseModel):
    type: Literal["VenueImportPreview"] = "VenueImportPreview"
    session_id: UUID
    revision: StrictInt = Field(ge=0)
    valid: StrictBool
    venue: VenueImportVenue
    layout_name: str
    layout_type: LayoutType
    files: list[VenueImportFile]
    zones: list[VenueImportZone]
    gates_count: int
    issues: list[VenueImportIssue]
    summary: VenueImportSummary


EventStatus = Literal["DRAFT", "PUBLISHED", "CANCELLED"]


class ShowtimeFormLayout(BaseModel):
    layout_id: UUID
    venue_name: str
    layout_name: str
    layout_type: LayoutType


class PricingFormLayout(ShowtimeFormLayout):
    venue_id: UUID


class EventFormLayout(PricingFormLayout):
    zone_count: int


class EventFormPrefill(BaseModel):
    category: LayoutType | None = Field(default=None, exclude_if=lambda value: value is None)
    title: str | None = Field(default=None, exclude_if=lambda value: value is None)
    home_team: str | None = Field(default=None, exclude_if=lambda value: value is None)
    away_team: str | None = Field(default=None, exclude_if=lambda value: value is None)
    league: str | None = Field(default=None, exclude_if=lambda value: value is None)
    round: str | None = Field(default=None, exclude_if=lambda value: value is None)
    max_tickets_per_order: int | None = Field(default=None, exclude_if=lambda value: value is None)
    seat_layout_id: UUID | None = Field(default=None, exclude_if=lambda value: value is None)


class EventForm(BaseModel):
    type: Literal["EventForm"] = "EventForm"
    prefill: EventFormPrefill
    layout: EventFormLayout | None


class ShowtimeFormPrefill(BaseModel):
    starts_at: datetime | None = Field(default=None, exclude_if=lambda value: value is None)
    ends_at: datetime | None = Field(default=None, exclude_if=lambda value: value is None)
    sale_opens_at: datetime | None = Field(default=None, exclude_if=lambda value: value is None)
    sale_closes_at: datetime | None = Field(default=None, exclude_if=lambda value: value is None)


class ExistingShowtime(BaseModel):
    showtime_id: UUID
    starts_at: datetime
    status: Literal["DRAFT", "SCHEDULED", "ON_SALE", "SALES_CLOSED", "FINISHED", "CANCELLED"]


class ShowtimeDraftForm(BaseModel):
    type: Literal["ShowtimeDraftForm"] = "ShowtimeDraftForm"
    event_id: UUID
    event_title: str
    event_status: EventStatus
    layout: ShowtimeFormLayout
    prefill: ShowtimeFormPrefill
    showtimes: list[ExistingShowtime]


class EventPricingTier(BaseModel):
    price_tier_id: UUID | None
    name: str
    price: int
    color: str
    suggested: bool
    rule_summary: str | None = None


class EventPricingZone(BaseModel):
    zone_id: UUID
    code: str
    label: str
    kind: Literal["SEATED", "STANDING"]
    capacity: int | None
    tier_name: str | None
    sales_enabled: bool
    suggested: bool


class EventPricingForm(BaseModel):
    type: Literal["EventPricingForm"] = "EventPricingForm"
    event_id: UUID
    event_title: str | None = None
    event_status: EventStatus
    layout: PricingFormLayout
    tiers: list[EventPricingTier]
    zones: list[EventPricingZone]


class PublishCondition(BaseModel):
    key: Literal["SHOWTIMES", "ZONES_ENABLED", "PRICES", "POSTER"]
    state: Literal["PASS", "WARN", "FAIL"]
    label: str
    detail: str


class PublishCheck(BaseModel):
    type: Literal["PublishCheck"] = "PublishCheck"
    event_id: UUID
    title: str
    checks: list[PublishCondition]


class ConfirmForm(StrEnum):
    BUYER = "BUYER"


class ConfirmRow(BaseModel):
    label: str
    value: str


class ConfirmAction(BaseModel):
    type: Literal["ConfirmAction"] = "ConfirmAction"
    action_id: UUID
    version: int
    operation: str
    expires_at: datetime
    # HOLD_SEATS có showtime_id để web đồng bộ sơ đồ. zone_id và seat_ids (chỉ khu ngồi)
    # nằm ở mức đầu khi giữ một khu, hoặc trong từng dòng của lines khi giữ nhiều khu.
    display: dict[str, object]
    form: ConfirmForm | None = None
    confirm_phrase: str | None = None
    rows: list[ConfirmRow] | None = Field(default=None, exclude_if=lambda value: value is None)


class ExecutionStatus(StrEnum):
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    UNKNOWN = "UNKNOWN"


class ActionResult(BaseModel):
    type: Literal["ActionResult"] = "ActionResult"
    action_id: UUID
    operation: str
    status: ExecutionStatus
    code: str | None = None
    message: str
    completed_steps: list[str] | None = Field(default=None, exclude_if=lambda value: value is None)
    # Sự kiện vừa tạo/công bố để web mở đúng panel; không có thì bỏ trường.
    event_id: UUID | None = Field(default=None, exclude_if=lambda value: value is None)


Block = (
    EventList
    | ShowtimeList
    | ZoneAvailability
    | SeatMap
    | OrderSummary
    | PaymentStatus
    | PaymentLink
    | TicketList
    | StatCards
    | AdminTable
    | VenueForm
    | VenueImportPreview
    | EventForm
    | ShowtimeDraftForm
    | EventPricingForm
    | PublishCheck
    | ConfirmAction
    | ActionResult
)
