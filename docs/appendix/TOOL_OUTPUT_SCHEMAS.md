# Agent Tool Output Schemas

Các schema của `data` trong kết quả tool. Runtime có thể cắt kết quả theo giới hạn byte và độ dài text. Projection Buyer có thể lược trường không có trong payload nguồn. Projection Admin từ Pydantic điền default trước khi áp dụng giới hạn. Các schema UI dùng [Wire Schemas](WIRE_SCHEMAS.md), còn từng tool dùng [Tool Schemas](TOOL_SCHEMAS.md).

## Result Envelope

| Branch | Fields |
| --- | --- |
| Success | `ok: true`, `data: object` theo schema của tool, `meta: {operation: string, observed_at: date-time, truncated: boolean}`. |
| Failure | `ok: false`, `error: {code: string, retryable: boolean, message?: string}`, `meta: {operation: string}`. |

`INVALID_ARGUMENT` là lỗi input hoặc ràng buộc nghiệp vụ của tool. `INVALID_REFERENCE` nghĩa là ID chưa được ghi nhận đúng loại trong hội thoại. `INVALID_TOOL_RESULT` nghĩa là dữ liệu trả về không phù hợp projection hay scope đã yêu cầu. `PROPOSAL_ALREADY_CREATED` chặn tạo thêm proposal sau lần thành công đầu tiên trong turn.

Khi một Buyer tool dựng `SeatMap`, Agent Loop có thể bổ sung `meta.current_seat_map: {showtime_id: uuid, zone_id: uuid | null}` trước khi model đọc kết quả.

## Error Code Families

| Source | Codes | Handling |
| --- | --- | --- |
| Tool schema and scope | `INVALID_ARGUMENT`, `INVALID_REFERENCE`, `INVALID_TOOL_RESULT` | Trả envelope lỗi cho model. Agent không đưa ValidationError thô vào kết quả. |
| Pending action | `ACTION_NOT_PENDING`, `FORM_REQUIRED`, `CONFIRM_PHRASE_REQUIRED`, `PROPOSAL_ALREADY_CREATED`, `FORM_SUBMITTED`, `STALE_PROPOSAL` | Kiểm action, tool order, form và snapshot. Một số nhánh confirm bằng nút dùng `turn.failed`. Xem [Agent Internal API](INTERNAL_API.md#confirmation-stream). |
| Runtime and dependency | `LIMIT_EXCEEDED`, `CONTEXT_LIMIT`, `TURN_IN_PROGRESS`, `BACKEND_UNAVAILABLE`, `EXECUTION_UNKNOWN` | Có thể xuất hiện ở turn/API hoặc outcome action, tùy giai đoạn. `EXECUTION_UNKNOWN` yêu cầu lookup/recovery theo operation. |
| Backend business codes | `VALIDATION_ERROR`, `FORBIDDEN`, `NOT_FOUND`, `RATE_LIMITED`, `SEAT_TAKEN`, `NOT_ENOUGH_STOCK`, `SHOWTIME_NOT_ON_SALE`, `ORDER_STATE_INVALID`, `HOLD_EXPIRED`, `MAX_TICKETS_EXCEEDED`, `PROFILE_REQUIRED`, `EVENT_INCOMPLETE`, `EVENT_LOCKED`, `SHOWTIME_LOCKED`, `SHOWTIME_CONFLICT`, `INVALID_SEAT_LAYOUT`, `ACTION_STATE_INVALID`, `PAYLOAD_TOO_LARGE`, `UNSUPPORTED_MEDIA_TYPE`, `TICKET_USED`, `TICKET_NOT_VALID`, `IDEMPOTENCY_CONFLICT` | Allowlist dùng khi chuyển mã Backend. Mã thực nhận tùy HTTP status, client path và operation spec. Các status và ví dụ chi tiết ở [Backend API Reference](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md). |

## ProfileFlags

Trạng thái hồ sơ dùng cho model.

| Field | Type | Description |
| --- | --- | --- |
| `has_full_name` | boolean | Tên có nội dung sau khi trim. |
| `has_phone` | boolean | Có số điện thoại. |

## PaymentOutput

Payment gần nhất theo schema [`_Payment`](#_payment). Nếu Backend trả `404 NOT_FOUND` cho payment, tool trả thành công với shape tối giản dưới đây.

| Field | Type | Description |
| --- | --- | --- |
| `order_id` | uuid | ID đơn nội bộ. |
| `status` | literal | `NONE`. |

## BuyerSeatMapOutput

Chỉ ghế `AVAILABLE` trong scope khu/hàng. Cắt danh sách ghế theo giới hạn projection.

| Field | Type | Description |
| --- | --- | --- |
| `available_count` | integer | Số ghế trống trong scope trước khi cắt. |
| `seats` | array | `{seat_id: uuid, row: string, number: integer, price: integer \| null}`. Giá lấy từ tier của khu. |

## AdminSeatMapOutput

Trả ghế ở mọi trạng thái trong scope. Khu đứng trả danh sách ghế rỗng.

| Field | Type | Description |
| --- | --- | --- |
| `showtime_id` | uuid | Suất. |
| `zone_id` | uuid | Khu. |
| `kind` | enum | `SEATED`, `STANDING`. |
| `available_count` | integer | Số ghế `AVAILABLE` hoặc `seats_left` của khu đứng. |
| `seats` | array | `{seat_id: uuid, row: string, number: integer, status: AVAILABLE \| HELD \| SOLD \| BLOCKED, price: integer \| null}`. |

## AdminZoneDetailOutput

Schema [`_AdminZoneDetail`](#_adminzonedetail) và thêm ID layout.

| Field | Type | Description |
| --- | --- | --- |
| `layout_id` | uuid | Phiên bản layout đã đọc. |

## ProposalOutput

Thông tin định danh proposal. Dữ liệu xác nhận để render đi qua block `ConfirmAction`.

| Field | Type | Description |
| --- | --- | --- |
| `status` | literal | `PROPOSED`. |
| `action_id` | uuid | ID action đang chờ. |
| `expires_at` | date-time | Hạn action có thể được confirm. |

## FormOpenedOutput

Các form Event, Showtime và Pricing đưa dữ liệu prefill qua UI block tương ứng.

| Field | Type | Description |
| --- | --- | --- |
| `status` | literal | `FORM_OPENED`. |

## VenuePrefillOutput

Dữ liệu model trả về trước khi dựng `VenueForm`.

| Field | Type | Description |
| --- | --- | --- |
| `prefill` | object | `{name?: string, city?: string, layout_name?: string, layout_type?: FOOTBALL \| CONCERT}`. |
| `upload_ids` | uuid[] | SVG upload đã được hội thoại ghi nhận. |

## ConfirmOutput

Outcome của execution được trả cho model. Guardrail từ chối confirm dùng envelope lỗi.

| Field | Type | Description |
| --- | --- | --- |
| `status` | enum | `SUCCEEDED`, `FAILED`, `UNKNOWN`. |
| `code?` | string | Mã outcome khi có. |
| `completed_steps?` | array | Các bước pricing đã hoàn tất, theo thứ tự execution. |

## RejectOutput

Action hiện tại bị từ chối thành công.

| Field | Type | Description |
| --- | --- | --- |
| `status` | literal | `REJECTED`. |

## MetricOutput

Một aggregate cho cửa sổ báo cáo.

| Field | Type | Description |
| --- | --- | --- |
| `metric` | enum | `tickets_sold`, `revenue`, `fill_rate`, `checkins`. |
| `unit` | enum | Theo metric trong [MetricCatalog](#metriccatalog). |
| `from, to` | date-time | Khoảng `[from,to)` theo giờ báo cáo. |
| `timezone` | literal | `Asia/Ho_Chi_Minh`. |
| `computed_at` | date-time | Mốc tính dữ liệu. |
| `value` | number | Số nguyên ngoại trừ `fill_rate`. |

## DashboardOutput

KPI và series cho cửa sổ được yêu cầu và cửa sổ trước đó.

| Field | Type | Description |
| --- | --- | --- |
| `from, to, computed_at` | date-time | Khoảng `[from,to)` và mốc tính dữ liệu. |
| `timezone` | literal | `Asia/Ho_Chi_Minh`. |
| `group_by` | enum | `day` hoặc `month`, theo nhóm thời gian của request. |
| `current, previous` | object | `{revenue: integer, tickets_sold: integer, new_users?: integer}`. |
| `on_sale_showtimes` | integer | Số suất đang bán. |
| `revenue, tickets` | object | `{metric: string, unit: string, from: date-time, to: date-time, timezone: string, computed_at: date-time, series: [{key: string, label: string, value: integer}]}`. |

## MetricCatalog

Danh mục nội bộ, không query Backend.

| Field | Type | Description |
| --- | --- | --- |
| `from, to, computed_at` | date-time | `computed_at` là mốc dựng danh mục. |
| `timezone` | literal | `Asia/Ho_Chi_Minh`. |
| `computed_at_basis` | literal | `catalog_generated_at`. |
| `interval` | literal | `[from,to)`. |
| `metrics` | array | Mỗi phần tử có `metric` và các trường định nghĩa liệt kê trong bảng bên dưới. |

| Metric | `unit` | `definition` | `time_basis` |
| --- | --- | --- | --- |
| `tickets_sold` | `"tickets"` | `"Tổng quantity của đơn PAID."` | `"paid_at"` |
| `revenue` | `"VND"` | `"Tổng quantity × unit_price của đơn PAID; không giảm theo vé VOID."` | `"paid_at"` |
| `fill_rate` | `"percent"` | `"100 × tổng sold / tổng capacity của suất SCHEDULED; mẫu bằng 0 trả 0."` | `"starts_at"` |
| `checkins` | `"checkins"` | `"Số vé USED khác nhau thuộc đơn PAID, theo lần quét OK đầu tiên."` | `"first_ok_scan"` |

## AdminOrderPage

Phân trang đơn đã lọc.

| Field | Type | Description |
| --- | --- | --- |
| `items` | array | Các trường summary tại [AdminOrderDetail](#adminorderdetail). |
| `next_cursor` | string hoặc null | Cursor trang sau. |

## AdminOrderDetail

Nhánh `NEEDS_REVIEW` chỉ trả ba field đầu và `message`, chuyển Admin sang portal. Summary dùng các trường tới `created_at`. Detail thêm các trường từ `items`.

| Field | Type | Description |
| --- | --- | --- |
| `order_id` | uuid | ID đơn. |
| `code` | string | Mã đơn. |
| `status` | enum | `PENDING`, `PAID`, `EXPIRED`, `CANCELLED`, `NEEDS_REVIEW`, `REJECTED`. |
| `message` | string | Chỉ trong nhánh `NEEDS_REVIEW`. |
| `event_title` | string | Tên event. |
| `starts_at, created_at` | date-time | Giờ diễn và giờ tạo đơn. |
| `total_amount` | integer | VND. |
| `items` | array | `{zone: string, row: string \| null, number: string \| null, quantity: integer, price: integer}`. |
| `expires_at` | date-time hoặc null | Hạn order. |
| `payments` | array | `{status: OPEN \| SUCCEEDED \| FAILED \| EXPIRED, amount: integer, last_response_code: string \| null}`. |
| `history` | array | `{status: OrderStatus, at: date-time}`. |

## AdminTicketPage

Phân trang vé đã lọc.

| Field | Type | Description |
| --- | --- | --- |
| `items` | array | `{ticket_id: uuid, code: string, status: ISSUED \| USED \| VOID, order_code: string, event_title: string, starts_at: date-time, zone: string, row: string \| null, number: string \| null}`. |
| `next_cursor` | string hoặc null | Cursor trang sau. |

## CheckinPage

Phân trang các lần quét của suất.

| Field | Type | Description |
| --- | --- | --- |
| `items` | array | `{ticket_code: string \| null, result: OK \| ALREADY_USED \| TICKET_VOID \| WRONG_SHOWTIME \| INVALID_QR, at: date-time}`. |
| `next_cursor` | string hoặc null | Cursor trang sau. |

## AuditPage

Phân trang các mục audit đã lọc.

| Field | Type | Description |
| --- | --- | --- |
| `items` | array | `{action: string, entity: string, entity_id: uuid \| null, actor_name: string \| null, via_agent: boolean, at: date-time}`. |
| `next_cursor` | string hoặc null | Cursor trang sau. |

## _Page[_Event]

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `items` | `array` · [`_Event`](#_event) | Có | — | — |
| `next_cursor` | `string` hoặc `null` | Không | Mặc định `null` | — |

## _EventDetail

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `event_id` | `string (uuid)` | Có | — | — |
| `title` | `string` | Có | — | — |
| `category` | `string` | Có | Giá trị `["FOOTBALL", "CONCERT"]` | — |
| `status` | `string` | Có | Giá trị `["DRAFT", "PUBLISHED", "CANCELLED"]` | — |
| `description` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `venue_name` | `string` | Có | — | — |
| `max_tickets_per_order` | `integer` | Có | Min `1` | — |
| `tiers` | `array` · [`_Tier`](#_tier) | Có | — | — |

## _Page[_Showtime]

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `items` | `array` · [`_Showtime`](#_showtime) | Có | — | — |
| `next_cursor` | `string` hoặc `null` | Không | Mặc định `null` | — |

## _Availability

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `showtime_id` | `string (uuid)` | Có | — | — |
| `status` | `string` | Có | Giá trị `["DRAFT", "SCHEDULED", "ON_SALE", "SALES_CLOSED", "FINISHED", "CANCELLED"]` | — |
| `sold_out` | `boolean` | Có | — | — |
| `zones` | `array` · [`_Zone`](#_zone) | Có | — | — |

## _Suggestion

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `seats` | `array` · [`_SuggestedSeat`](#_suggestedseat) | Có | — | — |
| `together` | `boolean` | Có | — | — |
| `seats_left` | `integer` | Có | Min `0` | — |
| `unit_price` | `integer` hoặc `null` | Có | anyOf #1 (Min `0`) | — |
| `total` | `integer` hoặc `null` | Có | anyOf #1 (Min `0`) | — |

## _Page[_Order]

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `items` | `array` · [`_Order`](#_order) | Có | — | — |
| `next_cursor` | `string` hoặc `null` | Không | Mặc định `null` | — |

## _Order

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `order_id` | `string (uuid)` | Có | — | — |
| `code` | `string` | Có | — | — |
| `status` | `string` | Có | Giá trị `["PENDING", "PAID", "EXPIRED", "CANCELLED", "NEEDS_REVIEW", "REJECTED"]` | — |
| `showtime_id` | `string (uuid)` | Có | — | — |
| `event_title` | `string` | Có | — | — |
| `starts_at` | `string` | Có | — | — |
| `items` | `array` · [`_OrderLine`](#_orderline) | Có | — | — |
| `total_amount` | `integer` | Có | Min `0` | — |
| `expires_at` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `paid_at` | `string` hoặc `null` | Không | Mặc định `null` | — |

## _Payment

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `order_id` | `string (uuid)` | Có | — | — |
| `status` | `string` | Có | Giá trị `["OPEN", "SUCCEEDED", "FAILED", "EXPIRED"]` | — |
| `amount` | `integer` | Có | Min `0` | — |
| `expires_at` | `string` | Có | — | — |

## _Page[_Ticket]

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `items` | `array` · [`_Ticket`](#_ticket) | Có | — | — |
| `next_cursor` | `string` hoặc `null` | Không | Mặc định `null` | — |

## _Page[_AdminVenueListItem]

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `items` | `array` · [`_AdminVenueListItem`](#_adminvenuelistitem) | Có | — | — |
| `next_cursor` | `string` hoặc `null` | Không | Mặc định `null` | — |

## _AdminVenue

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `venue_id` | `string (uuid)` | Có | — | — |
| `name` | `string` | Có | — | — |
| `city` | `string` | Có | — | — |
| `address` | `string` hoặc `null` | Không | Mặc định `null` | — |

## _Page[_AdminLayout]

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `items` | `array` · [`_AdminLayout`](#_adminlayout) | Có | — | — |
| `next_cursor` | `string` hoặc `null` | Không | Mặc định `null` | — |

## _AdminLayoutDetail

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `layout_id` | `string (uuid)` | Có | — | — |
| `venue_id` | `string (uuid)` | Có | — | — |
| `name` | `string` | Có | — | — |
| `version` | `integer` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min `1`) | — |
| `layout_type` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Giá trị `["FOOTBALL", "CONCERT"]`) | — |
| `zones` | `array` · [`_AdminZone`](#_adminzone) | Có | — | — |

## _AdminZoneDetail

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `zone_id` | `string (uuid)` | Có | — | — |
| `name` | `string` | Có | — | — |
| `code` | `string` | Có | — | — |
| `kind` | `string` | Có | Giá trị `["STANDING", "SEATED"]` | — |
| `capacity` | `integer` | Có | Min `0` | — |
| `rows` | `array` · [`_AdminLayoutRow`](#_adminlayoutrow) hoặc `null` | Không | Mặc định `null` | — |

## _AdminLayoutTree

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `venue_id` | `string (uuid)` | Có | — | — |
| `layout_type` | `string` | Có | Giá trị `["FOOTBALL", "CONCERT"]` | — |
| `items` | `array` · [`_AdminLayoutVersion`](#_adminlayoutversion) | Có | — | — |
| `next_cursor` | `string` hoặc `null` | Không | Mặc định `null` | — |

## _Page[_AdminEvent]

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `items` | `array` · [`_AdminEvent`](#_adminevent) | Có | — | — |
| `next_cursor` | `string` hoặc `null` | Không | Mặc định `null` | — |

## _AdminEventDetail

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `event_id` | `string (uuid)` | Có | — | — |
| `title` | `string` | Có | — | — |
| `category` | `string` | Có | Giá trị `["FOOTBALL", "CONCERT"]` | — |
| `status` | `string` | Có | Giá trị `["DRAFT", "PUBLISHED", "CANCELLED"]` | — |
| `visible` | `boolean` hoặc `null` | Không | Mặc định `null` | — |
| `layout_id` | `string (uuid)` hoặc `null` | Không | Mặc định `null` | — |
| `disabled_zone_ids` | `array` · `string (uuid)` | Không | — | — |
| `showtimes` | `array` · [`_AdminShowtime`](#_adminshowtime) | Có | — | — |
| `price_tiers` | `array` · [`_AdminTier`](#_admintier) | Có | — | — |
| `zone_prices` | `array` · [`_AdminAssignment`](#_adminassignment) | Có | — | — |

## _AdminPricePreview

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `event_id` | `string (uuid)` | Có | — | — |
| `total_sku_count` | `integer` | Có | Min `0` | — |
| `zones` | `array` · [`_AdminZonePreview`](#_adminzonepreview) | Có | — | — |

## _Event

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `event_id` | `string (uuid)` | Có | — | — |
| `title` | `string` | Có | — | — |
| `category` | `string` | Có | Giá trị `["FOOTBALL", "CONCERT"]` | — |
| `city_name` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `venue_name` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `first_starts_at` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `price_from` | `integer` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min `0`) | — |
| `on_sale` | `boolean` | Có | — | — |

## _Tier

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `name` | `string` | Có | — | — |
| `price` | `integer` | Có | Min `0` | — |

## _Showtime

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `showtime_id` | `string (uuid)` | Có | — | — |
| `starts_at` | `string` | Có | — | — |
| `ends_at` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `status` | `string` | Có | Giá trị `["DRAFT", "SCHEDULED", "ON_SALE", "SALES_CLOSED", "FINISHED", "CANCELLED"]` | — |
| `sold_out` | `boolean` | Có | — | — |
| `sale_opens_at` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `venue_name` | `string` hoặc `null` | Có | Read-only `true` | — |

## _Zone

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `zone_id` | `string (uuid)` | Có | — | — |
| `name` | `string` | Có | — | — |
| `seating` | `string` | Có | Giá trị `["STANDING", "SEATED"]` | — |
| `seats_left` | `integer` | Có | — | — |
| `tier_name` | `string` hoặc `null` | Có | Read-only `true` | — |
| `price` | `integer` hoặc `null` | Có | Read-only `true`<br>anyOf #1 (Min `0`) | — |

## _SuggestedSeat

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `seat_id` | `string (uuid)` | Có | — | — |
| `row` | `string` | Có | — | — |
| `number` | `integer` | Có | — | — |
| `row_rank` | `integer` | Có | Min `1` | — |

## _OrderLine

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `zone` | `string` | Có | — | — |
| `row` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `number` | `integer` hoặc `null` | Không | Mặc định `null` | — |
| `price` | `integer` | Có | Min `0` | — |
| `quantity` | `integer` | Có | Min `1` | — |

## _Ticket

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `ticket_id` | `string (uuid)` | Có | — | — |
| `code` | `string` | Có | — | — |
| `status` | `string` | Có | Giá trị `["ISSUED", "USED", "VOID"]` | — |
| `order_code` | `string` | Có | — | — |
| `event_title` | `string` | Có | — | — |
| `starts_at` | `string` | Có | — | — |
| `zone` | `string` | Có | — | — |
| `row` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `number` | `integer` hoặc `null` | Không | Mặc định `null` | — |

## _AdminVenueListItem

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `venue_id` | `string (uuid)` | Có | — | — |
| `name` | `string` | Có | — | — |
| `city` | `string` | Có | — | — |
| `address` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `city_name` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `layout_count` | `integer` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min `0`) | — |
| `published_layout_count` | `integer` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min `0`) | — |
| `draft_layout_count` | `integer` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min `0`) | — |

## _AdminLayout

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `layout_id` | `string (uuid)` | Có | — | — |
| `venue_id` | `string (uuid)` | Có | — | — |
| `name` | `string` | Có | — | — |
| `version` | `integer` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min `1`) | — |
| `layout_type` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Giá trị `["FOOTBALL", "CONCERT"]`) | — |

## _AdminZone

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `zone_id` | `string (uuid)` | Có | — | — |
| `name` | `string` | Có | — | — |
| `code` | `string` | Có | — | — |
| `kind` | `string` | Có | Giá trị `["STANDING", "SEATED"]` | — |
| `capacity` | `integer` | Có | Min `0` | — |

## _AdminLayoutRow

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `row_label` | `string` | Có | — | — |
| `seats` | `array` · [`_AdminLayoutSeat`](#_adminlayoutseat) | Có | — | — |

## _AdminLayoutSeat

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `seat_id` | `string (uuid)` | Có | — | — |
| `number` | `integer` | Có | Min `1` | — |

## _AdminLayoutVersion

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `layout_id` | `string (uuid)` | Có | — | — |
| `name` | `string` | Có | — | — |
| `version` | `integer` | Có | Min `1` | — |
| `status` | `string` | Có | Giá trị `["DRAFT", "PUBLISHED"]` | — |
| `overview_id` | `string (uuid)` hoặc `null` | Không | Mặc định `null` | — |
| `overview_name` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `overview_status` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `published_at` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `zones` | `array` · [`_AdminZone`](#_adminzone) | Có | — | — |

## _AdminEvent

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `event_id` | `string (uuid)` | Có | — | — |
| `title` | `string` | Có | — | — |
| `category` | `string` | Có | Giá trị `["FOOTBALL", "CONCERT"]` | — |
| `status` | `string` | Có | Giá trị `["DRAFT", "PUBLISHED", "CANCELLED"]` | — |
| `visible` | `boolean` hoặc `null` | Không | Mặc định `null` | — |

## _AdminAssignment

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `zone_id` | `string (uuid)` | Có | — | — |
| `price_tier_id` | `string (uuid)` | Có | — | — |
| `display_name` | `string` hoặc `null` | Không | Mặc định `null` | — |

## _AdminShowtime

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `showtime_id` | `string (uuid)` | Có | — | — |
| `layout_id` | `string (uuid)` | Có | — | — |
| `starts_at` | `string` | Có | — | — |
| `status` | `string` | Có | Giá trị `["DRAFT", "SCHEDULED", "ON_SALE", "SALES_CLOSED", "FINISHED", "CANCELLED"]` | — |
| `sale_closes_at` | `string` hoặc `null` | Không | Mặc định `null` | — |
| `cancelled_at` | `string` hoặc `null` | Không | Mặc định `null` | — |

## _AdminTier

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `name` | `string` | Có | — | — |
| `price` | `integer` | Có | Min `0` | — |
| `price_tier_id` | `string (uuid)` | Có | — | — |
| `color` | `string` hoặc `null` | Không | Mặc định `null` | — |

## _AdminZonePreview

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `zone_id` | `string (uuid)` | Có | — | — |
| `zone_name` | `string` | Có | — | — |
| `sku_count` | `integer` | Có | Min `0` | — |
