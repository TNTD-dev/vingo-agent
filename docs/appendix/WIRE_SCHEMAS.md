# Agent Wire Schemas

Các schema sinh từ Pydantic models ở biên HTTP Agent. Giao thức và các nhánh status nằm trong [Agent Internal API](INTERNAL_API.md). Kết quả tool cho model nằm trong [Tool Output Schemas](TOOL_OUTPUT_SCHEMAS.md).

Cột Required thể hiện field bắt buộc theo schema. Field có default hoặc nullable vẫn cần được diễn giải theo runtime. JSON response có thể bổ sung default, và một số trường được chủ động lược khi không có dữ liệu.

## Request Models

- [`SelectionLine`](#selectionline)
- [`EventDraft`](#eventdraft) · [`PricingDraft`](#pricingdraft) · [`PricingTierDraft`](#pricingtierdraft) · [`PricingZoneDraft`](#pricingzonedraft) · [`Selection`](#selection) · [`SelectionType`](#selectiontype)
- [`ShowtimeDraft`](#showtimedraft) · [`VenueDraft`](#venuedraft) · [`VisibleAction`](#visibleaction) · [`SendMessageRequest`](#sendmessagerequest) · [`Buyer`](#buyer) · [`ConfirmRequest`](#confirmrequest)
- [`RejectRequest`](#rejectrequest)

### EventDraft

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `category` | `string` | Có | Giá trị `["FOOTBALL", "CONCERT"]` | — |
| `title` | `string` | Có | Min length `1`<br>Max length `200` | — |
| `description` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Max length `2000`) | — |
| `home_team` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `away_team` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `league` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `round` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `seat_layout_id` | `string (uuid)` | Có | — | — |
| `max_tickets_per_order` | `integer` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min `1`<br>Max `20`) | — |
| `poster_mobile_url` | `string (uri)` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min length `1`) | — |
| `poster_desktop_url` | `string (uri)` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min length `1`) | — |

### PricingDraft

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `event_id` | `string (uuid)` | Có | — | — |
| `tiers` | `array` · [`PricingTierDraft`](#pricingtierdraft) | Có | — | — |
| `zones` | `array` · [`PricingZoneDraft`](#pricingzonedraft) | Có | — | — |

### PricingTierDraft

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `name` | `string` | Có | Min length `1`<br>Max length `200` | — |
| `price` | `integer` | Có | Max `4611686018427387`<br>Min (loại trừ) `0` | — |
| `color` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Pattern `"^#[0-9A-Fa-f]{6}$"`) | — |
| `price_tier_id` | `string (uuid)` hoặc `null` | Không | Mặc định `null` | — |

### PricingZoneDraft

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `zone_id` | `string (uuid)` | Có | — | — |
| `tier_name` | `string` hoặc `null` | Có | anyOf #1 (Min length `1`<br>Max length `200`) | — |

### Selection

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `type` | [`SelectionType`](#selectiontype) | Có | — | — |
| `ids` | `array` · `string (uuid)` | Có | Min items `1`<br>Max items `200` | — |

### SelectionLine

| Field | Type | Required | Constraints |
| --- | --- | --- | --- |
| `zone_id` | `string (uuid)` | Có | ID khu. |
| `seat_ids` | `array` · `string (uuid)` | Có với ghế ngồi | 1–20 UUID khác nhau. |
| `quantity` | `integer` | Có với vé đứng | 1–20. |

Mỗi dòng gửi đúng một trong `seat_ids` và `quantity`. Gửi cả hai key bị từ chối, kể cả khi một giá trị là `null`.

### SelectionType

`string` · Giá trị `["EVENT", "SHOWTIME", "ZONE", "SEATS", "ORDER", "TICKET"]`

### ShowtimeDraft

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `event_id` | `string (uuid)` | Có | — | — |
| `starts_at` | `string (date-time)` | Có | — | — |
| `ends_at` | `string (date-time)` | Có | — | — |
| `sale_opens_at` | `string (date-time)` | Có | — | — |
| `sale_closes_at` | `string (date-time)` | Có | — | — |

### VenueDraft

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `name` | `string` | Có | Min length `1`<br>Max length `200` | — |
| `address` | `string` | Có | Min length `1`<br>Max length `500` | — |
| `city` | `string` | Có | Min length `1`<br>Max length `100` | — |
| `district` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Max length `100`) | — |
| `lat` | `number` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min `-90`<br>Max `90`) | — |
| `lng` | `number` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min `-180`<br>Max `180`) | — |
| `layout_name` | `string` | Có | Min length `1`<br>Max length `200` | — |
| `layout_type` | `string` | Có | Giá trị `["FOOTBALL", "CONCERT"]` | — |
| `seat_map_types` | `array` · `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Max items `3`, phần tử `["FOOTBALL", "CONCERT"]`) | Chỉ định loại cho từng sơ đồ khu khi nhập kèm nhiều tệp SVG. |

### VisibleAction

Thẻ ConfirmAction đang hiện trên web; điều kiện để confirm/reject bằng tin nhắn.

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `action_id` | `string (uuid)` | Có | — | — |
| `version` | `integer` | Có | Min `1` | — |

### SendMessageRequest

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `command_id` | `string (uuid)` | Có | — | — |
| `text` | `string` | Có | — | — |
| `selection` | [`Selection`](#selection) hoặc `null` | Không | Mặc định `null` | — |
| `selection_lines` | `array` · [`SelectionLine`](#selectionline) hoặc `null` | Không | Mặc định `null`; 1–10 khu khác nhau | Không gửi cùng `selection`. |
| `visible_action` | [`VisibleAction`](#visibleaction) hoặc `null` | Không | Mặc định `null` | — |
| `upload_ids` | `array` · `string (uuid)` | Không | Max items `4` | — |
| `venue_draft` | [`VenueDraft`](#venuedraft) hoặc `null` | Không | Mặc định `null` | — |
| `event_draft` | [`EventDraft`](#eventdraft) hoặc `null` | Không | Mặc định `null` | — |
| `showtime_draft` | [`ShowtimeDraft`](#showtimedraft) hoặc `null` | Không | Mặc định `null` | — |
| `pricing_draft` | [`PricingDraft`](#pricingdraft) hoặc `null` | Không | Mặc định `null` | — |

### Buyer

Form người mua trên thẻ thanh toán. Không lưu, không đưa vào model.

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `full_name` | `string` | Có | Min length `1`<br>Max length `200` | — |
| `email` | `string` | Có | Min length `3`<br>Max length `320` | — |
| `phone` | `string` | Có | Min length `6`<br>Max length `20` | — |

### ConfirmRequest

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `command_id` | `string (uuid)` | Có | — | — |
| `version` | `integer` | Có | Min `1` | — |
| `buyer` | [`Buyer`](#buyer) hoặc `null` | Không | Mặc định `null` | — |
| `confirm_phrase` | `string` hoặc `null` | Không | Mặc định `null` | — |

### RejectRequest

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `command_id` | `string (uuid)` | Có | — | — |
| `version` | `integer` | Có | Min `1` | — |

## Response Models

- [`Role`](#role) · [`CreateConversationResponse`](#createconversationresponse) · [`ConversationView`](#conversationview) · [`TurnState`](#turnstate) · [`TurnView`](#turnview) · [`RejectResponse`](#rejectresponse)
- [`EventType`](#eventtype) · [`StreamEvent`](#streamevent)

### Role

`string` · Giá trị `["BUYER", "ADMIN"]`

### CreateConversationResponse

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `conversation_id` | `string (uuid)` | Có | — | — |
| `role` | [`Role`](#role) | Có | — | — |

### ConversationView

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `conversation_id` | `string (uuid)` | Có | — | — |
| `role` | [`Role`](#role) | Có | — | — |
| `messages` | `array` · `object` | Có | Phần tử (Additional properties `true`) | — |
| `pending_action` | `object` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Additional properties `true`) | — |

### TurnState

`string` · Giá trị `["RUNNING", "COMPLETED", "AWAITING_CONFIRMATION", "FAILED"]`

### TurnView

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `turn_id` | `string (uuid)` | Có | — | — |
| `state` | [`TurnState`](#turnstate) | Có | — | — |
| `text` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `blocks` | `array` · `object` | Không | Mặc định `[]`<br>Phần tử (Additional properties `true`) | — |

### RejectResponse

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `state` | `string` | Có | — | — |

### EventType

`string` · Giá trị `["turn.started", "progress", "text.delta", "text.reset", "block", "notice", "turn.completed", "turn.failed"]`

### StreamEvent

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `turn_id` | `string (uuid)` | Có | — | — |
| `seq` | `integer` | Có | — | — |
| `type` | [`EventType`](#eventtype) | Có | — | — |
| `payload` | `object` | Không | Mặc định `{}`<br>Additional properties `true` | — |

## UI Block Models

- [`EventList`](#eventlist) · [`ShowtimeList`](#showtimelist) · [`ZoneAvailability`](#zoneavailability) · [`SeatMap`](#seatmap) · [`OrderSummary`](#ordersummary) · [`PaymentStatus`](#paymentstatus)
- [`PaymentLink`](#paymentlink) · [`TicketList`](#ticketlist) · [`StatCards`](#statcards) · [`AdminTable`](#admintable) · [`VenueForm`](#venueform) · [`VenueImportPreview`](#venueimportpreview)
- [`EventForm`](#eventform) · [`ShowtimeDraftForm`](#showtimedraftform) · [`EventPricingForm`](#eventpricingform) · [`PublishCheck`](#publishcheck) · [`ConfirmAction`](#confirmaction) · [`ActionResult`](#actionresult)

### ActionResult

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `type` | `string` | Không | Giá trị cố định `"ActionResult"`<br>Mặc định `"ActionResult"` | — |
| `action_id` | `string (uuid)` | Có | — | — |
| `operation` | `string` | Có | — | — |
| `status` | [`ExecutionStatus`](#executionstatus) | Có | — | — |
| `code` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `message` | `string` | Có | — | — |
| `completed_steps` | `array` · `string` hoặc `null` | Không | Mặc định `null` | — |
| `event_id` | `string (uuid)` hoặc `null` | Không | Mặc định `null` | — |

### AdminTable

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `type` | `string` | Không | Giá trị cố định `"AdminTable"`<br>Mặc định `"AdminTable"` | — |
| `kind` | [`AdminTableKind`](#admintablekind) | Có | — | — |
| `columns` | `array` · `string` | Có | — | — |
| `rows` | `array` · `array` · JSON bất kỳ | Có | — | — |

### AdminTableKind

`string` · Giá trị `["ORDERS", "CHECKINS", "AUDIT_LOGS", "EVENTS", "VENUES", "LAYOUTS", "TICKETS"]`

### ConfirmAction

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `type` | `string` | Không | Giá trị cố định `"ConfirmAction"`<br>Mặc định `"ConfirmAction"` | — |
| `action_id` | `string (uuid)` | Có | — | — |
| `version` | `integer` | Có | — | — |
| `operation` | `string` | Có | — | — |
| `expires_at` | `string (date-time)` | Có | — | — |
| `display` | `object` | Có | Additional properties `true` | — |
| `form` | [`ConfirmForm`](#confirmform) hoặc `null` | Không | Mặc định `null` | — |
| `confirm_phrase` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `rows` | `array` · [`ConfirmRow`](#confirmrow) hoặc `null` | Không | Mặc định `null` | — |

### ConfirmForm

`string` · Giá trị `["BUYER"]`

### ConfirmRow

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `label` | `string` | Có | — | — |
| `value` | `string` | Có | — | — |

### EventForm

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `type` | `string` | Không | Giá trị cố định `"EventForm"`<br>Mặc định `"EventForm"` | — |
| `prefill` | [`EventFormPrefill`](#eventformprefill) | Có | — | — |
| `layout` | [`EventFormLayout`](#eventformlayout) hoặc `null` | Có | — | — |

### EventFormLayout

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `layout_id` | `string (uuid)` | Có | — | — |
| `venue_name` | `string` | Có | — | — |
| `layout_name` | `string` | Có | — | — |
| `layout_type` | `string` | Có | Giá trị `["FOOTBALL", "CONCERT"]` | — |
| `venue_id` | `string (uuid)` | Có | — | — |
| `zone_count` | `integer` | Có | — | — |

### EventFormPrefill

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `category` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Giá trị `["FOOTBALL", "CONCERT"]`) | — |
| `title` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `home_team` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `away_team` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `league` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `round` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `max_tickets_per_order` | `integer` hoặc `null` | Không | Mặc định `null` | — |
| `seat_layout_id` | `string (uuid)` hoặc `null` | Không | Mặc định `null` | — |

### EventItem

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `event_id` | `string (uuid)` | Có | — | — |
| `title` | `string` | Có | — | — |
| `city_name` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `venue_name` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `first_starts_at` | `string (date-time)` hoặc `null` | Không | Mặc định `null` | — |
| `price_from` | `integer` hoặc `null` | Không | Mặc định `null` | — |
| `on_sale` | `boolean` hoặc `null` | Không | Mặc định `null` | — |
| `image_url` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `category` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Giá trị `["FOOTBALL", "CONCERT"]`) | — |
| `sale_opens_at` | `string (date-time)` hoặc `null` | Không | Mặc định `null` | — |

### EventList

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `type` | `string` | Không | Giá trị cố định `"EventList"`<br>Mặc định `"EventList"` | — |
| `items` | `array` · [`EventItem`](#eventitem) | Có | — | — |

### EventPricingForm

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `type` | `string` | Không | Giá trị cố định `"EventPricingForm"`<br>Mặc định `"EventPricingForm"` | — |
| `event_id` | `string (uuid)` | Có | — | — |
| `event_title` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `event_status` | `string` | Có | Giá trị `["DRAFT", "PUBLISHED", "CANCELLED"]` | — |
| `layout` | [`PricingFormLayout`](#pricingformlayout) | Có | — | — |
| `tiers` | `array` · [`EventPricingTier`](#eventpricingtier) | Có | — | — |
| `zones` | `array` · [`EventPricingZone`](#eventpricingzone) | Có | — | — |

### EventPricingTier

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `price_tier_id` | `string (uuid)` hoặc `null` | Có | — | — |
| `name` | `string` | Có | — | — |
| `price` | `integer` | Có | — | — |
| `color` | `string` | Có | — | — |
| `suggested` | `boolean` | Có | — | — |
| `rule_summary` | `string` hoặc `null` | Không | Mặc định `null` | — |

### EventPricingZone

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `zone_id` | `string (uuid)` | Có | — | — |
| `code` | `string` | Có | — | — |
| `label` | `string` | Có | — | — |
| `kind` | `string` | Có | Giá trị `["SEATED", "STANDING"]` | — |
| `capacity` | `integer` hoặc `null` | Có | — | — |
| `tier_name` | `string` hoặc `null` | Có | — | — |
| `sales_enabled` | `boolean` | Có | — | — |
| `suggested` | `boolean` | Có | — | — |

### ExecutionStatus

`string` · Giá trị `["SUCCEEDED", "FAILED", "UNKNOWN"]`

### ExistingShowtime

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `showtime_id` | `string (uuid)` | Có | — | — |
| `starts_at` | `string (date-time)` | Có | — | — |
| `status` | `string` | Có | Giá trị `["DRAFT", "SCHEDULED", "ON_SALE", "SALES_CLOSED", "FINISHED", "CANCELLED"]` | — |

### OrderLine

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `zone` | `string` | Có | — | — |
| `row` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `number` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `price` | `integer` | Có | — | — |
| `quantity` | `integer` | Không | Mặc định `1` | — |

### OrderSummary

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `type` | `string` | Không | Giá trị cố định `"OrderSummary"`<br>Mặc định `"OrderSummary"` | — |
| `order_id` | `string (uuid)` | Có | — | — |
| `code` | `string` | Có | — | — |
| `status` | `string` | Có | — | — |
| `event_title` | `string` | Có | — | — |
| `starts_at` | `string (date-time)` | Có | — | — |
| `items` | `array` · [`OrderLine`](#orderline) | Có | — | — |
| `total_amount` | `integer` | Có | — | — |
| `expires_at` | `string (date-time)` hoặc `null` | Không | Mặc định `null` | — |

### PaymentLink

Chỉ dựng từ kết quả thực thi createPayment; URL không bao giờ vào model.

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `type` | `string` | Không | Giá trị cố định `"PaymentLink"`<br>Mặc định `"PaymentLink"` | — |
| `order_id` | `string (uuid)` | Có | — | — |
| `payment_url` | `string` | Có | — | — |
| `expires_at` | `string (date-time)` | Có | — | — |

### PaymentStatus

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `type` | `string` | Không | Giá trị cố định `"PaymentStatus"`<br>Mặc định `"PaymentStatus"` | — |
| `order_id` | `string (uuid)` | Có | — | — |
| `status` | `string` | Có | — | — |
| `amount` | `integer` | Có | — | — |
| `expires_at` | `string (date-time)` hoặc `null` | Không | Mặc định `null` | — |

### PricingFormLayout

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `layout_id` | `string (uuid)` | Có | — | — |
| `venue_name` | `string` | Có | — | — |
| `layout_name` | `string` | Có | — | — |
| `layout_type` | `string` | Có | Giá trị `["FOOTBALL", "CONCERT"]` | — |
| `venue_id` | `string (uuid)` | Có | — | — |

### PublishCheck

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `type` | `string` | Không | Giá trị cố định `"PublishCheck"`<br>Mặc định `"PublishCheck"` | — |
| `event_id` | `string (uuid)` | Có | — | — |
| `title` | `string` | Có | — | — |
| `checks` | `array` · [`PublishCondition`](#publishcondition) | Có | — | — |

### PublishCondition

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `key` | `string` | Có | Giá trị `["SHOWTIMES", "ZONES_ENABLED", "PRICES", "POSTER"]` | — |
| `state` | `string` | Có | Giá trị `["PASS", "WARN", "FAIL"]` | — |
| `label` | `string` | Có | — | — |
| `detail` | `string` | Có | — | — |

### SeatItem

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `seat_id` | `string (uuid)` | Có | — | — |
| `row` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `number` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `price` | `integer` hoặc `null` | Không | Mặc định `null` | — |
| `status` | `string` hoặc `null` | Không | Mặc định `null` | — |

### SeatMap

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `type` | `string` | Không | Giá trị cố định `"SeatMap"`<br>Mặc định `"SeatMap"` | — |
| `showtime_id` | `string (uuid)` | Có | — | — |
| `zone_id` | `string (uuid)` hoặc `null` | Không | Mặc định `null` | — |
| `available_count` | `integer` | Có | — | — |
| `seats` | `array` · [`SeatItem`](#seatitem) | Có | — | — |
| `quantity` | `integer` hoặc `null` | Không | Mặc định `null` | — |

### Seating

`string` · Giá trị `["STANDING", "SEATED"]`

### ShowtimeDraftForm

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `type` | `string` | Không | Giá trị cố định `"ShowtimeDraftForm"`<br>Mặc định `"ShowtimeDraftForm"` | — |
| `event_id` | `string (uuid)` | Có | — | — |
| `event_title` | `string` | Có | — | — |
| `event_status` | `string` | Có | Giá trị `["DRAFT", "PUBLISHED", "CANCELLED"]` | — |
| `layout` | [`ShowtimeFormLayout`](#showtimeformlayout) | Có | — | — |
| `prefill` | [`ShowtimeFormPrefill`](#showtimeformprefill) | Có | — | — |
| `showtimes` | `array` · [`ExistingShowtime`](#existingshowtime) | Có | — | — |

### ShowtimeFormLayout

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `layout_id` | `string (uuid)` | Có | — | — |
| `venue_name` | `string` | Có | — | — |
| `layout_name` | `string` | Có | — | — |
| `layout_type` | `string` | Có | Giá trị `["FOOTBALL", "CONCERT"]` | — |

### ShowtimeFormPrefill

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `starts_at` | `string (date-time)` hoặc `null` | Không | Mặc định `null` | — |
| `ends_at` | `string (date-time)` hoặc `null` | Không | Mặc định `null` | — |
| `sale_opens_at` | `string (date-time)` hoặc `null` | Không | Mặc định `null` | — |
| `sale_closes_at` | `string (date-time)` hoặc `null` | Không | Mặc định `null` | — |

### ShowtimeItem

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `showtime_id` | `string (uuid)` | Có | — | — |
| `starts_at` | `string (date-time)` | Có | — | — |
| `venue_name` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `status` | `string` | Có | — | — |
| `sold_out` | `boolean` | Có | — | — |
| `sale_opens_at` | `string (date-time)` hoặc `null` | Không | Mặc định `null` | — |

### ShowtimeList

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `type` | `string` | Không | Giá trị cố định `"ShowtimeList"`<br>Mặc định `"ShowtimeList"` | — |
| `items` | `array` · [`ShowtimeItem`](#showtimeitem) | Có | — | — |
| `event_title` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `image_url` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `venue_name` | `string` hoặc `null` | Không | Mặc định `null` | — |

### StatCards

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `type` | `string` | Không | Giá trị cố định `"StatCards"`<br>Mặc định `"StatCards"` | — |
| `metric` | `string` | Có | — | — |
| `unit` | `string` | Có | — | — |
| `from` | `string (date-time)` | Có | — | — |
| `to` | `string (date-time)` | Có | — | — |
| `timezone` | `string` | Có | — | — |
| `computed_at` | `string (date-time)` | Có | — | — |
| `value` | `integer` hoặc `number` hoặc `null` | Không | Mặc định `null` | — |
| `series` | `array` · `object` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Phần tử (Additional properties `true`)) | — |
| `alternates` | `array` · [`StatCardAlternate`](#statcardalternate) hoặc `null` | Không | Lược khi `null` | Series bổ sung của dashboard. |

### StatCardAlternate

| Field | Type | Required |
| --- | --- | --- |
| `metric` | `string` | Có |
| `unit` | `string` | Có |
| `value` | `integer` hoặc `number` | Có |
| `series` | `array` · `object` | Có |

### TicketItem

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `ticket_id` | `string (uuid)` | Có | — | — |
| `code` | `string` | Có | — | — |
| `status` | `string` | Có | — | — |
| `event_title` | `string` | Có | — | — |
| `starts_at` | `string (date-time)` | Có | — | — |
| `zone` | `string` | Có | — | — |
| `row` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `number` | `string` hoặc `null` | Không | Mặc định `null` | — |

### TicketList

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `type` | `string` | Không | Giá trị cố định `"TicketList"`<br>Mặc định `"TicketList"` | — |
| `items` | `array` · [`TicketItem`](#ticketitem) | Có | — | — |

### VenueForm

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `type` | `string` | Không | Giá trị cố định `"VenueForm"`<br>Mặc định `"VenueForm"` | — |
| `prefill` | [`VenueFormPrefill`](#venueformprefill) | Có | — | — |
| `upload_ids` | `array` · `string (uuid)` | Có | — | — |

### VenueFormPrefill

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `name` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `city` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `layout_name` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `layout_type` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Giá trị `["FOOTBALL", "CONCERT"]`) | — |

### VenueImportFile

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `role` | `string` | Có | Giá trị `["OVERVIEW", "SEAT_LAYOUT"]` | — |
| `name` | `string` | Có | — | — |
| `status` | `string` | Có | Giá trị `["UPLOADED", "VALIDATED", "INVALID"]` | — |
| `issues` | `array` · [`VenueImportIssue`](#venueimportissue) | Không | — | — |

### VenueImportIssue

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `reason` | `string` | Có | — | — |
| `message` | `string` | Có | — | — |
| `layer_id` | `string` hoặc `null` | Không | Mặc định `null` | — |

### VenueImportPreview

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `type` | `string` | Không | Giá trị cố định `"VenueImportPreview"`<br>Mặc định `"VenueImportPreview"` | — |
| `session_id` | `string (uuid)` | Có | — | — |
| `revision` | `integer` | Có | Min `0` | — |
| `valid` | `boolean` | Có | — | — |
| `venue` | [`VenueImportVenue`](#venueimportvenue) | Có | — | — |
| `layout_name` | `string` | Có | — | — |
| `layout_type` | `string` | Có | Giá trị `["FOOTBALL", "CONCERT"]` | — |
| `files` | `array` · [`VenueImportFile`](#venueimportfile) | Có | — | — |
| `zones` | `array` · [`VenueImportZone`](#venueimportzone) | Có | — | — |
| `gates_count` | `integer` | Có | — | — |
| `issues` | `array` · [`VenueImportIssue`](#venueimportissue) | Có | — | — |
| `summary` | [`VenueImportSummary`](#venueimportsummary) | Có | — | — |

### VenueImportSummary

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `zones` | `integer` | Có | — | — |
| `seats` | `integer` | Có | — | — |

### VenueImportVenue

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `venue_id` | `string (uuid)` hoặc `null` | Có | — | — |
| `name` | `string` | Có | — | — |
| `address` | `string` | Có | — | — |
| `city` | `string` | Có | — | — |

### VenueImportZone

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `code` | `string` | Có | — | — |
| `label` | `string` | Có | — | — |
| `kind` | `string` | Có | Giá trị `["SEATED", "STANDING"]` | — |
| `capacity` | `integer` | Có | Min `0` | — |
| `seat_count` | `integer` | Có | Min `0` | — |
| `svg_id` | `string` | Có | — | — |

### ZoneAvailability

Giữ lại để đọc dữ liệu lịch sử hội thoại cũ; khi chạy thật `get_availability` dựng block [`SeatMap`](#seatmap).

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `type` | `string` | Không | Giá trị cố định `"ZoneAvailability"`<br>Mặc định `"ZoneAvailability"` | — |
| `showtime_id` | `string (uuid)` | Có | — | — |
| `zones` | `array` · [`ZoneItem`](#zoneitem) | Có | — | — |

### ZoneItem

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `zone_id` | `string (uuid)` | Có | — | — |
| `name` | `string` | Có | — | — |
| `seating` | [`Seating`](#seating) | Có | — | — |
| `price` | `integer` | Có | — | — |
| `seats_left` | `integer` | Có | — | — |

## Operation-Specific Payloads

### Buyer Confirmation Display

`ConfirmAction.display` được dựng từ snapshot của proposal. Browser dùng để hiển thị và đồng bộ selection. Các giá trị tiền là số nguyên VND.

| Operation | Display Fields | Confirmation |
| --- | --- | --- |
| `HOLD_SEATS`, một khu | `showtime_id`, `zone_id`, `zone`, `quantity`, `unit_price`, `total`, `currency: "VND"`. Khu ngồi có `seat_ids: uuid[]` và `seats: string[]` gồm nhãn hàng-số. Có thể có `event` và `showtime`. | Input xác nhận gồm `command_id` và `version`. |
| `HOLD_SEATS`, nhiều khu | `showtime_id`, `quantity`, `total`, `currency: "VND"` và `lines[]`. Mỗi dòng có `zone_id`, `zone`, `seating`, `quantity`, `unit_price`, `subtotal`. Dòng `SEATED` có thêm `seat_ids` và `seats`. Có thể có `event` và `showtime`. | Mutation dùng một hold request cho các ghế và các khu đứng. Web dùng `lines` để đọc thẻ theo từng khu. |
| `CREATE_PAYMENT` | `order_code`, `event`, `total_amount`, `currency: "VND"`, `expires_at`. | `form="BUYER"` trên block. Nút gửi `buyer` trong body. Nếu tạo payment thành công có thể nhận `PaymentLink`. |
| `CANCEL_ORDER` | `order_code`, `event`, `total_amount`. | Xem `ActionResult` và trạng thái order sau khi thực thi. |
| `RESEND_MY_TICKET` | `ticket_code`, `event`, `zone`, `row` và `number` khi có. | Kết quả xác nhận nói về thao tác xếp hàng email. |

### Admin Confirmation Display

- Thẻ Admin có thể mang `rows[]` gồm `{label, value}` đã dựng cho Web. Catalog update có `display.changes[]` với `{field, before, after}`. `before` và `after` phụ thuộc trường thay đổi, gồm cả chuỗi, danh sách hạng/khu hoặc `null`. Runtime dựng các dòng hiển thị từ diff khi có `changes`.
- `PUBLISH_EVENT` dùng payload [PublishCheck](#publishcheck) sau khi tách `type` và bổ sung `note`. Check thất bại có thể trả block `PublishCheck` độc lập và envelope lỗi.
- `CANCEL_EVENT` và `CANCEL_SHOWTIME` có `confirm_phrase`. Chữ xác nhận gửi bằng nút và phải khớp phrase của action.
- `BLOCK_SEATS` có `showtime_id`, `seat_ids`, `reason`. `UNBLOCK_SEATS` dùng cùng shape và không có `reason`.

### Reporting Blocks

- `StatCards` từ `queryMetric` mang `value`. Dashboard đưa `metric: "revenue"`, `unit: "VND"`, `value` từ `current.revenue` và `series` từ `revenue.series`. Mỗi phần tử series gồm `key`, `label`, `value`. Dashboard thêm `alternates[]` cho số vé bán. Cả hai series có đủ bucket ngày hoặc tháng thuộc khoảng `[from,to)` theo timezone báo cáo, điền `0` khi dữ liệu nguồn không có bucket. Projection cho model vẫn có KPI kỳ trước. Các trường metric, unit, mốc thời gian đã khai báo tại [StatCards](#statcards).
- `AdminTable` dùng `columns: string[]` và `rows: array[]`, mỗi giá trị tương ứng vị trí cột. `kind` chọn bảng. Một số table chỉ hiển thị tập con của projection cho model.
