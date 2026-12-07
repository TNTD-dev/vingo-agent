# Agent Tool Schemas

Input dưới đây là JSON Schema của runtime registry trước bước chuyển đổi của model provider. Description lấy từ tool definition mà model nhận. Tool được bọc bằng validation strict trước khi chạy. Field lạ ở object gốc bị từ chối. Danh sách có tên kết thúc bằng `_ids` bị từ chối nếu có phần tử trùng. Context như principal, conversation và form draft do runtime truyền riêng.

Mỗi mục chỉ rõ schema của `data` trả về cho model và UI block tương ứng. [Tool Output Schemas](TOOL_OUTPUT_SCHEMAS.md) mô tả envelope và từng projection, [Wire Schemas](WIRE_SCHEMAS.md) mô tả UI block, [Tool Execution](TOOL_EXECUTION.md) mô tả điều kiện confirm và recovery.

## Buyer Tools

17 tool trong registry mặc định của `BUYER`.

- [`search_events`](#buyer-search_events) · [`get_event`](#buyer-get_event) · [`list_event_showtimes`](#buyer-list_event_showtimes) · [`get_availability`](#buyer-get_availability) · [`get_seatmap`](#buyer-get_seatmap) · [`suggest_seats`](#buyer-suggest_seats)
- [`get_me`](#buyer-get_me) · [`list_my_orders`](#buyer-list_my_orders) · [`get_order`](#buyer-get_order) · [`get_payment`](#buyer-get_payment) · [`list_my_tickets`](#buyer-list_my_tickets) · [`propose_hold_seats`](#buyer-propose_hold_seats)
- [`propose_create_payment`](#buyer-propose_create_payment) · [`propose_cancel_order`](#buyer-propose_cancel_order) · [`propose_resend_my_ticket`](#buyer-propose_resend_my_ticket) · [`confirm_pending_action`](#buyer-confirm_pending_action) · [`reject_pending_action`](#buyer-reject_pending_action)

### Buyer search_events

Tìm sự kiện theo từ khóa, loại, thành phố, khoảng thời gian [from, to) và khoảng giá VND.

Hiểu ngày theo giờ Việt Nam. Chỉ chọn relevance khi có từ khóa. Giữ nguyên bộ lọc và sort khi dùng cursor.

- **Backend operation** · [`searchEvents`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#searchevents)
- **Model data** · [`_Page[_Event]`](TOOL_OUTPUT_SCHEMAS.md#_page_event)
- **UI block** · [`EventList`](WIRE_SCHEMAS.md#eventlist)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `q` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min length `1`<br>Max length `200`) | Từ khóa tìm kiếm của operation. |
| `category` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Giá trị `["FOOTBALL", "CONCERT"]`) | Loại sự kiện. |
| `city` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Max length `100`) | Thành phố của sân hoặc bộ lọc thành phố cho tìm kiếm. |
| `from` | `string (date-time)` hoặc `null` | Không | Mặc định `null` | Biên bắt đầu của bộ lọc thời gian. |
| `to` | `string (date-time)` hoặc `null` | Không | Mặc định `null` | Biên kết thúc của bộ lọc thời gian. |
| `price_min` | `integer` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min `0`) | Giá tối thiểu theo VND để lọc kết quả. |
| `price_max` | `integer` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min `0`) | Giá tối đa theo VND để lọc kết quả. |
| `sort` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Giá trị `["relevance", "starts_at", "price", "popularity"]`) | Thứ tự sắp xếp danh sách. |
| `cursor` | `string` hoặc `null` | Không | Mặc định `null` | Cursor do lần đọc trước trả về. |
| `limit` | `integer` | Không | Mặc định `10`<br>Min `1`<br>Max `20` | Số bản ghi tối đa của một trang. |

### Buyer get_event

Xem chi tiết sự kiện đã chọn, gồm sân, hạng vé, giá và số vé tối đa mỗi đơn.

- **Backend operation** · [`getEvent`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#getevent)
- **Model data** · [`_EventDetail`](TOOL_OUTPUT_SCHEMAS.md#_eventdetail)
- **UI block** · —

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `event_id` | `string (uuid)` | Có | — | UUID sự kiện. |

### Buyer list_event_showtimes

Xem các suất của sự kiện đã chọn, giờ mở bán và suất nào đã hết vé.

- **Backend operation** · [`listEventShowtimes`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#listeventshowtimes)
- **Model data** · [`_Page[_Showtime]`](TOOL_OUTPUT_SCHEMAS.md#_page_showtime)
- **UI block** · [`ShowtimeList`](WIRE_SCHEMAS.md#showtimelist)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `event_id` | `string (uuid)` | Có | — | UUID sự kiện. |

### Buyer get_availability

Xem số chỗ còn, giá vé và loại khu đứng (STANDING) hoặc khu ngồi (SEATED) của suất.

zone_id mở sẵn khu trên sơ đồ; quantity đặt trước số vé nếu đã biết. Vẫn trả dữ liệu mọi khu.

- **Backend operation** · [`getAvailability`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#getavailability)
- **Model data** · [`_Availability`](TOOL_OUTPUT_SCHEMAS.md#_availability)
- **UI block** · [`SeatMap`](WIRE_SCHEMAS.md#seatmap). Block có thể cần làm giàu hoặc cập nhật theo selection của turn.

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `showtime_id` | `string (uuid)` | Có | — | UUID suất diễn. |
| `zone_id` | `string (uuid)` hoặc `null` | Không | Mặc định `null` | UUID khu. |
| `quantity` | `integer` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min `1`<br>Max `20`) | Số lượng dùng cho block khi đã có zone. |

### Buyer get_seatmap

Tra ghế cụ thể trong khu ngồi. Trả tối đa 60 ghế trống theo hàng. Nếu bị cắt, hỏi người dùng chọn hàng.

- **Backend operation** · [`getSeatmap`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#getseatmap)
- **Model data** · [`BuyerSeatMapOutput`](TOOL_OUTPUT_SCHEMAS.md#buyerseatmapoutput)
- **UI block** · [`SeatMap`](WIRE_SCHEMAS.md#seatmap)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `showtime_id` | `string (uuid)` | Có | — | UUID suất diễn. |
| `zone_id` | `string (uuid)` | Có | — | UUID khu. |
| `row` | `string` hoặc `null` | Không | Mặc định `null` | Tên hoặc mã hàng dùng để lọc ghế trong khu. |

### Buyer suggest_seats

Gợi ý 1–10 ghế chỉ cho khu ngồi, ưu tiên ghế có số liền nhau trong cùng hàng.

position chỉ xếp thứ tự ưu tiên các hàng trong khu đã chọn.

- **Backend operation** · [`suggestSeats`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#suggestseats)
- **Model data** · [`_Suggestion`](TOOL_OUTPUT_SCHEMAS.md#_suggestion)
- **UI block** · [`SeatMap`](WIRE_SCHEMAS.md#seatmap)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `showtime_id` | `string (uuid)` | Có | — | UUID suất diễn. |
| `zone_id` | `string (uuid)` | Có | — | UUID khu. |
| `quantity` | `integer` | Có | Min `1`<br>Max `10` | Số ghế hoặc vé đứng cần cho khu đã chọn. |
| `position` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Giá trị `["FRONT", "MIDDLE", "BACK"]`) | Ưu tiên hàng trước, giữa hoặc sau trong khu khi gợi ý ghế. |

### Buyer get_me

Trả has_full_name và has_phone khi user hỏi hồ sơ đã đủ chưa. Không chặn thanh toán: thẻ thanh toán có form
để điền thông tin còn thiếu.

- **Backend operation** · [`getMe`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#getme)
- **Model data** · [`ProfileFlags`](TOOL_OUTPUT_SCHEMAS.md#profileflags)
- **UI block** · —

**Input** · `{}`

### Buyer list_my_orders

Tìm đơn của người dùng hiện tại theo trạng thái, dùng cursor để xem trang tiếp.

- **Backend operation** · [`listMyOrders`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#listmyorders)
- **Model data** · [`_Page[_Order]`](TOOL_OUTPUT_SCHEMAS.md#_page_order)
- **UI block** · —

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `status` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Giá trị `["PENDING", "PAID", "EXPIRED", "CANCELLED", "NEEDS_REVIEW", "REJECTED"]`) | Trạng thái cần lọc theo enum của operation. |
| `cursor` | `string` hoặc `null` | Không | Mặc định `null` | Cursor do lần đọc trước trả về. |
| `limit` | `integer` | Không | Mặc định `10`<br>Min `1`<br>Max `20` | Số bản ghi tối đa của một trang. |

### Buyer get_order

Xem trạng thái mới nhất, chi tiết vé, tổng tiền và hạn giữ chỗ của đơn. Truyền mã đơn (EV0001).

- **Backend operation** · [`getOrder`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#getorder)
- **Model data** · [`_Order`](TOOL_OUTPUT_SCHEMAS.md#_order)
- **UI block** · [`OrderSummary`](WIRE_SCHEMAS.md#ordersummary)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `order` | `string` | Có | Min length `1`<br>Max length `36` | Mã đơn (ví dụ EV0001) lấy từ list_my_orders; đơn user chọn trên web thì dùng order_id. |

### Buyer get_payment

Tra cùng get_order khi người dùng hỏi đã thanh toán chưa. Truyền mã đơn (EV0001). Trả trạng thái, số tiền và
hạn thanh toán.

- **Backend operation** · [`getPayment`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#getpayment)
- **Model data** · [`PaymentOutput`](TOOL_OUTPUT_SCHEMAS.md#paymentoutput)
- **UI block** · [`PaymentStatus`](WIRE_SCHEMAS.md#paymentstatus). Không sinh block khi `status=NONE`.

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `order` | `string` | Có | Min length `1`<br>Max length `36` | Mã đơn (ví dụ EV0001) lấy từ list_my_orders; đơn user chọn trên web thì dùng order_id. |

### Buyer list_my_tickets

Tìm vé của người dùng hiện tại để xem vé, mở QR trên thẻ vé hoặc chọn vé gửi lại.
Bỏ when tương đương when=upcoming (vé sắp tới). Dùng when=past để xem vé đã qua.
Nếu người dùng không nêu thời gian, tra vé sắp tới trước. Nếu danh sách đó rỗng, gọi lại với when=past
trước khi báo không có vé.

- **Backend operation** · [`listMyTickets`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#listmytickets)
- **Model data** · [`_Page[_Ticket]`](TOOL_OUTPUT_SCHEMAS.md#_page_ticket)
- **UI block** · [`TicketList`](WIRE_SCHEMAS.md#ticketlist)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `when` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Giá trị `["upcoming", "past"]`) | Nhóm thời gian để lọc danh sách vé. |
| `status` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Giá trị `["ISSUED", "USED", "VOID"]`) | Trạng thái cần lọc theo enum của operation. |
| `cursor` | `string` hoặc `null` | Không | Mặc định `null` | Cursor do lần đọc trước trả về. |
| `limit` | `integer` | Không | Mặc định `10`<br>Min `1`<br>Max `20` | Số bản ghi tối đa của một trang. |

### Buyer propose_hold_seats

Đề xuất giữ vé theo suất, khu và số lượng. Khu ngồi cần đủ ID ghế đã chọn, khu đứng bỏ seat_ids.
Muốn mua nhiều khu trong một đơn (ví dụ ghế VIP và khu đứng GA): khu thứ nhất qua zone_id, quantity, seat_ids,
các khu còn lại trong more_zones (mỗi khu zone_id, quantity, và seat_ids nếu là khu ngồi).

- **Backend operation** · [`holdSeats`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#holdseats)
- **Model data** · [`ProposalOutput`](TOOL_OUTPUT_SCHEMAS.md#proposaloutput)
- **UI block** · [`ConfirmAction`](WIRE_SCHEMAS.md#confirmaction)

**Runtime rules** · Các zone và seat ID phải khác nhau trên toàn yêu cầu. Mỗi khu ngồi cần đủ ghế đúng khu, mỗi khu đứng lược `seat_ids`. Tối đa 10 khu. Tool đọc lại availability, giá và nếu là khu ngồi thì kiểm từng ghế. Backend áp giới hạn vé mỗi đơn và giữ inventory sau confirm.

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `showtime_id` | `string (uuid)` | Có | — | UUID suất diễn. |
| `zone_id` | `string (uuid)` | Có | — | UUID khu. |
| `quantity` | `integer` | Có | Min `1` | Số vé của khu đầu. Với khu ngồi phải bằng số seat ID. |
| `seat_ids` | `array` · `string (uuid)` hoặc `null` | Không | Mặc định `null` | Tập ghế đã chọn của khu ngồi. Bỏ trường này cho khu đứng. |
| `more_zones` | `array` · [`ZoneLine`](#buyer-propose_hold_seats-zoneline) hoặc `null` | Không | Mặc định `null` | Các khu bổ sung ngoài khu chỉ định ở cấp đầu. |

#### Buyer propose_hold_seats ZoneLine

Một khu trong đơn nhiều khu: khu ngồi gửi đủ seat_ids (số ghế = quantity), khu đứng bỏ seat_ids.

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `zone_id` | `string (uuid)` | Có | — | UUID khu. |
| `quantity` | `integer` | Có | Min `1` | Số vé của khu bổ sung trong `more_zones`. Với khu ngồi phải bằng số seat ID. |
| `seat_ids` | `array` · `string (uuid)` hoặc `null` | Không | Mặc định `null` | Tập ghế đã chọn của khu ngồi. Bỏ trường này cho khu đứng. |

### Buyer propose_create_payment

Đề xuất thanh toán đơn PENDING theo mã đơn (EV0001); thẻ có form người mua điền họ tên, email, SĐT còn thiếu.
Hạn = thời gian giữ ghế còn lại.

- **Backend operation** · [`createPayment`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#createpayment)
- **Model data** · [`ProposalOutput`](TOOL_OUTPUT_SCHEMAS.md#proposaloutput)
- **UI block** · [`ConfirmAction`](WIRE_SCHEMAS.md#confirmaction)

**Runtime rules** · Chỉ đề xuất khi đơn chưa hết hạn giữ chỗ và còn `PENDING`. Buyer form đi qua nút confirm, do code xử lý ngoài input model.

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `order` | `string` | Có | Min length `1`<br>Max length `36` | Mã đơn (ví dụ EV0001) lấy từ list_my_orders; đơn user chọn trên web thì dùng order_id. |

### Buyer propose_cancel_order

Đề xuất hủy đơn PENDING theo mã đơn (EV0001) và nhả ghế.

- **Backend operation** · [`cancelOrder`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#cancelorder)
- **Model data** · [`ProposalOutput`](TOOL_OUTPUT_SCHEMAS.md#proposaloutput)
- **UI block** · [`ConfirmAction`](WIRE_SCHEMAS.md#confirmaction)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `order` | `string` | Có | Min length `1`<br>Max length `36` | Mã đơn (ví dụ EV0001) lấy từ list_my_orders; đơn user chọn trên web thì dùng order_id. |

### Buyer propose_resend_my_ticket

Đề xuất gửi lại vé ISSUED tới email trên đơn.

- **Backend operation** · [`resendMyTicket`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#resendmyticket)
- **Model data** · [`ProposalOutput`](TOOL_OUTPUT_SCHEMAS.md#proposaloutput)
- **UI block** · [`ConfirmAction`](WIRE_SCHEMAS.md#confirmaction)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `ticket_id` | `string (uuid)` | Có | — | UUID vé đã chọn. |

### Buyer confirm_pending_action

Gọi khi người dùng đồng ý rõ ràng với thẻ xác nhận đang hiện ("ok", "chốt", "lấy luôn").
Phải là tool đầu tiên của lượt. Câu mơ hồ thì hỏi lại, không gọi.

- **Backend operation** · Do proposal đang hiển thị quyết định.
- **Model data** · [`ConfirmOutput`](TOOL_OUTPUT_SCHEMAS.md#confirmoutput)
- **UI block** · [`ActionResult`](WIRE_SCHEMAS.md#actionresult), [`OrderSummary`](WIRE_SCHEMAS.md#ordersummary), [`PaymentLink`](WIRE_SCHEMAS.md#paymentlink), [`ConfirmAction`](WIRE_SCHEMAS.md#confirmaction). Block bổ sung tùy operation và trạng thái thực thi.

**Runtime rules** · Phải là tool call đầu, khớp ID/version của thẻ, và không yêu cầu nhập form hoặc phrase qua UI.

**Input** · `{}`

### Buyer reject_pending_action

Gọi khi người dùng từ chối thẻ xác nhận đang hiện ("thôi", "bỏ đi").

- **Backend operation** · Do proposal đang hiển thị quyết định.
- **Model data** · [`RejectOutput`](TOOL_OUTPUT_SCHEMAS.md#rejectoutput)
- **UI block** · —

**Runtime rules** · Phải là tool call đầu và khớp ID/version của proposal đang chờ.

**Input** · `{}`

## Admin Tools

43 tool trong registry mặc định của `ADMIN`.

- [`get_admin_dashboard`](#admin-get_admin_dashboard) · [`query_metric`](#admin-query_metric) · [`list_metrics`](#admin-list_metrics) · [`list_venues`](#admin-list_venues) · [`get_admin_venue`](#admin-get_admin_venue) · [`list_seat_layouts`](#admin-list_seat_layouts)
- [`get_seat_layout`](#admin-get_seat_layout) · [`get_seat_layout_zone`](#admin-get_seat_layout_zone) · [`get_admin_layout_tree`](#admin-get_admin_layout_tree) · [`list_admin_events`](#admin-list_admin_events) · [`get_admin_event`](#admin-get_admin_event) · [`get_zone_prices_preview`](#admin-get_zone_prices_preview)
- [`admin_list_tickets`](#admin-admin_list_tickets) · [`admin_list_orders`](#admin-admin_list_orders) · [`admin_get_order`](#admin-admin_get_order) · [`list_showtime_checkins`](#admin-list_showtime_checkins) · [`list_audit_logs`](#admin-list_audit_logs) · [`propose_create_venue`](#admin-propose_create_venue)
- [`propose_update_venue`](#admin-propose_update_venue) · [`propose_update_event`](#admin-propose_update_event) · [`propose_update_showtime`](#admin-propose_update_showtime) · [`propose_update_price_tiers`](#admin-propose_update_price_tiers) · [`propose_add_tier_price`](#admin-propose_add_tier_price) · [`propose_update_zone_prices`](#admin-propose_update_zone_prices)
- [`propose_create_event`](#admin-propose_create_event) · [`propose_create_showtime`](#admin-propose_create_showtime) · [`propose_publish_event`](#admin-propose_publish_event) · [`propose_block_seats`](#admin-propose_block_seats) · [`propose_unblock_seats`](#admin-propose_unblock_seats) · [`propose_admin_resend_ticket`](#admin-propose_admin_resend_ticket)
- [`confirm_pending_action`](#admin-confirm_pending_action) · [`reject_pending_action`](#admin-reject_pending_action) · [`get_seatmap`](#admin-get_seatmap) · [`propose_cancel_event`](#admin-propose_cancel_event) · [`propose_cancel_showtime`](#admin-propose_cancel_showtime) · [`propose_seat_layout`](#admin-propose_seat_layout)
- [`propose_update_event_visibility`](#admin-propose_update_event_visibility) · [`propose_update_zone_sales`](#admin-propose_update_zone_sales) · [`start_new_venue`](#admin-start_new_venue) · [`start_new_event`](#admin-start_new_event) · [`start_new_showtime`](#admin-start_new_showtime) · [`start_event_pricing`](#admin-start_event_pricing)
- [`propose_event_pricing`](#admin-propose_event_pricing)

### Admin get_admin_dashboard

Tổng quan và chuỗi theo ngày/tháng giờ VN, tối đa 366 ngày; cần đủ khoảng thời gian.

- **Backend operation** · [`getAdminDashboard`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#getadmindashboard)
- **Model data** · [`DashboardOutput`](TOOL_OUTPUT_SCHEMAS.md#dashboardoutput)
- **UI block** · [`StatCards`](WIRE_SCHEMAS.md#statcards)

**Runtime rules** · Timestamp phải có offset. Cửa sổ tăng theo thời gian và tối đa 366 ngày.

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `time_from` | `string (date-time)` | Có | — | Biên đầu của cửa sổ báo cáo. |
| `time_to` | `string (date-time)` | Có | — | Biên cuối của cửa sổ báo cáo, loại trừ mốc này. |
| `group_by` | `string` | Không | Giá trị `["day", "month"]`<br>Mặc định `"day"` | Độ hạt để gom series báo cáo. |

### Admin query_metric

Một số liệu tổng trong [time_from,time_to), tối đa 366 ngày; chuỗi ngày/tháng dùng dashboard.

- **Backend operation** · [`queryMetric`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#querymetric)
- **Model data** · [`MetricOutput`](TOOL_OUTPUT_SCHEMAS.md#metricoutput)
- **UI block** · [`StatCards`](WIRE_SCHEMAS.md#statcards)

**Runtime rules** · Timestamp phải có offset. Cửa sổ tăng theo thời gian và tối đa 366 ngày.

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `metric` | `string` | Có | Giá trị `["tickets_sold", "revenue", "fill_rate", "checkins"]` | Metric cần tính trên cửa sổ thời gian. |
| `time_from` | `string (date-time)` | Có | — | Biên đầu của cửa sổ báo cáo. |
| `time_to` | `string (date-time)` | Có | — | Biên cuối của cửa sổ báo cáo, loại trừ mốc này. |
| `event_id` | `string (uuid)` hoặc `null` | Không | Mặc định `null` | UUID sự kiện. |
| `showtime_id` | `string (uuid)` hoặc `null` | Không | Mặc định `null` | UUID suất diễn. |

### Admin list_metrics

Danh mục cho khoảng ≤366 ngày; computed_at là lúc dựng danh mục, không phải lúc đo.

- **Backend operation** · Điều phối nội bộ.
- **Model data** · [`MetricCatalog`](TOOL_OUTPUT_SCHEMAS.md#metriccatalog)
- **UI block** · —

**Runtime rules** · Timestamp phải có offset. Cửa sổ tăng theo thời gian và tối đa 366 ngày.

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `time_from` | `string (date-time)` | Có | — | Biên đầu của cửa sổ báo cáo. |
| `time_to` | `string (date-time)` | Có | — | Biên cuối của cửa sổ báo cáo, loại trừ mốc này. |

### Admin list_venues

Tìm sân.

- **Backend operation** · [`listVenues`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#listvenues)
- **Model data** · [`_Page[_AdminVenueListItem]`](TOOL_OUTPUT_SCHEMAS.md#_page_adminvenuelistitem)
- **UI block** · [`AdminTable`](WIRE_SCHEMAS.md#admintable)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `q` | `string` hoặc `null` | Không | Mặc định `null` | Từ khóa tìm kiếm của operation. |
| `cursor` | `string` hoặc `null` | Không | Mặc định `null` | Cursor do lần đọc trước trả về. |
| `limit` | `integer` | Không | Mặc định `10`<br>Min `1`<br>Max `20` | Số bản ghi tối đa của một trang. |

### Admin get_admin_venue

Chi tiết sân đã chọn.

- **Backend operation** · [`getAdminVenue`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#getadminvenue)
- **Model data** · [`_AdminVenue`](TOOL_OUTPUT_SCHEMAS.md#_adminvenue)
- **UI block** · —

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `venue_id` | `string (uuid)` | Có | — | UUID sân. |

### Admin list_seat_layouts

Các sơ đồ ghế (layout) của một sân.

- **Backend operation** · [`listSeatLayouts`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#listseatlayouts)
- **Model data** · [`_Page[_AdminLayout]`](TOOL_OUTPUT_SCHEMAS.md#_page_adminlayout)
- **UI block** · [`AdminTable`](WIRE_SCHEMAS.md#admintable)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `venue_id` | `string (uuid)` | Có | — | UUID sân. |
| `cursor` | `string` hoặc `null` | Không | Mặc định `null` | Cursor do lần đọc trước trả về. |
| `limit` | `integer` | Không | Mặc định `10`<br>Min `1`<br>Max `20` | Số bản ghi tối đa của một trang. |

### Admin get_seat_layout

Chi tiết layout và các khu (zone_id, sức chứa), không gồm SVG.

- **Backend operation** · [`getSeatLayout`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#getseatlayout)
- **Model data** · [`_AdminLayoutDetail`](TOOL_OUTPUT_SCHEMAS.md#_adminlayoutdetail)
- **UI block** · —

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `layout_id` | `string (uuid)` | Có | — | UUID phiên bản layout đã biết. |

### Admin get_seat_layout_zone

Xem hàng và số ghế của khu ngồi, hoặc sức chứa khu đứng, trên đúng phiên bản layout.

- **Backend operation** · [`getSeatLayoutZone`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#getseatlayoutzone)
- **Model data** · [`AdminZoneDetailOutput`](TOOL_OUTPUT_SCHEMAS.md#adminzonedetailoutput)
- **UI block** · —

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `layout_id` | `string (uuid)` | Có | — | UUID phiên bản layout đã biết. |
| `zone_id` | `string (uuid)` | Có | — | UUID khu. |

### Admin get_admin_layout_tree

Xem các phiên bản layout của sân theo loại, mới trước, kèm thông tin nền và các khu.

- **Backend operation** · [`getAdminLayoutTree`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#getadminlayouttree)
- **Model data** · [`_AdminLayoutTree`](TOOL_OUTPUT_SCHEMAS.md#_adminlayouttree)
- **UI block** · [`AdminTable`](WIRE_SCHEMAS.md#admintable)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `venue_id` | `string (uuid)` | Có | — | UUID sân. |
| `layout_type` | `string` | Có | Giá trị `["FOOTBALL", "CONCERT"]` | Loại layout cần tìm hoặc chuẩn bị. |
| `cursor` | `string` hoặc `null` | Không | Mặc định `null` | Cursor do lần đọc trước trả về. |
| `limit` | `integer` | Không | Mặc định `10`<br>Min `1`<br>Max `20` | Số bản ghi tối đa của một trang. |

### Admin list_admin_events

Sự kiện mọi trạng thái, kể cả DRAFT.

- **Backend operation** · [`listAdminEvents`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#listadminevents)
- **Model data** · [`_Page[_AdminEvent]`](TOOL_OUTPUT_SCHEMAS.md#_page_adminevent)
- **UI block** · [`AdminTable`](WIRE_SCHEMAS.md#admintable)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `q` | `string` hoặc `null` | Không | Mặc định `null` | Từ khóa tìm kiếm của operation. |
| `status` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Giá trị `["DRAFT", "PUBLISHED", "CANCELLED"]`) | Trạng thái cần lọc theo enum của operation. |
| `cursor` | `string` hoặc `null` | Không | Mặc định `null` | Cursor do lần đọc trước trả về. |
| `limit` | `integer` | Không | Mặc định `10`<br>Min `1`<br>Max `20` | Số bản ghi tối đa của một trang. |

### Admin get_admin_event

Chi tiết sự kiện và các suất (kèm layout_id).

- **Backend operation** · [`getAdminEvent`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#getadminevent)
- **Model data** · [`_AdminEventDetail`](TOOL_OUTPUT_SCHEMAS.md#_admineventdetail)
- **UI block** · —

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `event_id` | `string (uuid)` | Có | — | UUID sự kiện. |

### Admin get_zone_prices_preview

Xem trước tổng SKU và SKU mỗi khu cho toàn bộ danh sách gán hạng vé.

- **Backend operation** · [`previewZonePrices`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#previewzoneprices)
- **Model data** · [`_AdminPricePreview`](TOOL_OUTPUT_SCHEMAS.md#_adminpricepreview)
- **UI block** · —

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `event_id` | `string (uuid)` | Có | — | UUID sự kiện. |
| `assignments` | `array` · [`ZonePriceInput`](#admin-get_zone_prices_preview-zonepriceinput) | Có | — | Các hạng được gán cho khu. Schema phần tử xác định dùng UUID hay mã khu. |

#### Admin get_zone_prices_preview ZonePriceInput

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `zone_id` | `string (uuid)` | Có | — | UUID khu. |
| `price_tier_id` | `string (uuid)` | Có | — | UUID hạng vé gán cho khu. |
| `display_name` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min length `1`<br>Max length `200`) | Tên hiển thị riêng của khu. |

### Admin admin_list_tickets

Tra vé với ít nhất một bộ lọc nghiệp vụ, không trả QR/contact.

- **Backend operation** · [`adminListTickets`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#adminlisttickets)
- **Model data** · [`AdminTicketPage`](TOOL_OUTPUT_SCHEMAS.md#adminticketpage)
- **UI block** · [`AdminTable`](WIRE_SCHEMAS.md#admintable)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `showtime_id` | `string (uuid)` hoặc `null` | Không | Mặc định `null` | UUID suất diễn. |
| `order_id` | `string (uuid)` hoặc `null` | Không | Mặc định `null` | UUID của đơn đã chọn. |
| `code` | `string` hoặc `null` | Không | Mặc định `null` | Mã vé dùng để lọc. |
| `status` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Giá trị `["ISSUED", "USED", "VOID"]`) | Trạng thái cần lọc theo enum của operation. |
| `cursor` | `string` hoặc `null` | Không | Mặc định `null` | Cursor do lần đọc trước trả về. |
| `limit` | `integer` | Không | Mặc định `10`<br>Min `1`<br>Max `20` | Số bản ghi tối đa của một trang. |

### Admin admin_list_orders

Tra đơn bằng mã; email/SĐT và NEEDS_REVIEW dùng Admin Portal.

- **Backend operation** · [`adminListOrders`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#adminlistorders)
- **Model data** · [`AdminOrderPage`](TOOL_OUTPUT_SCHEMAS.md#adminorderpage)
- **UI block** · [`AdminTable`](WIRE_SCHEMAS.md#admintable)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `status` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Giá trị `["PENDING", "PAID", "EXPIRED", "CANCELLED", "NEEDS_REVIEW", "REJECTED"]`) | Trạng thái cần lọc theo enum của operation. |
| `event_id` | `string (uuid)` hoặc `null` | Không | Mặc định `null` | UUID sự kiện. |
| `showtime_id` | `string (uuid)` hoặc `null` | Không | Mặc định `null` | UUID suất diễn. |
| `q` | `string` hoặc `null` | Không | Mặc định `null` | Từ khóa tìm kiếm của operation. |
| `cursor` | `string` hoặc `null` | Không | Mặc định `null` | Cursor do lần đọc trước trả về. |
| `limit` | `integer` | Không | Mặc định `10`<br>Min `1`<br>Max `20` | Số bản ghi tối đa của một trang. |

### Admin admin_get_order

Đơn đã chọn, payments và lịch sử an toàn; NEEDS_REVIEW chỉ báo trạng thái/Portal.

- **Backend operation** · [`adminGetOrder`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#admingetorder)
- **Model data** · [`AdminOrderDetail`](TOOL_OUTPUT_SCHEMAS.md#adminorderdetail)
- **UI block** · [`OrderSummary`](WIRE_SCHEMAS.md#ordersummary), [`AdminTable`](WIRE_SCHEMAS.md#admintable). Chọn `AdminTable` khi `NEEDS_REVIEW`.

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `order_id` | `string (uuid)` | Có | — | UUID của đơn đã chọn. |

### Admin list_showtime_checkins

Các lần quét của suất đã chọn, gồm kết quả và thời gian; không trả QR.

- **Backend operation** · [`listShowtimeCheckins`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#listshowtimecheckins)
- **Model data** · [`CheckinPage`](TOOL_OUTPUT_SCHEMAS.md#checkinpage)
- **UI block** · [`AdminTable`](WIRE_SCHEMAS.md#admintable)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `showtime_id` | `string (uuid)` | Có | — | UUID suất diễn. |
| `cursor` | `string` hoặc `null` | Không | Mặc định `null` | Cursor do lần đọc trước trả về. |
| `limit` | `integer` | Không | Mặc định `10`<br>Min `1`<br>Max `20` | Số bản ghi tối đa của một trang. |

### Admin list_audit_logs

Nhật ký thao tác an toàn, không before/after; entity_id cần entity và Ref đúng loại.

- **Backend operation** · [`listAuditLogs`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#listauditlogs)
- **Model data** · [`AuditPage`](TOOL_OUTPUT_SCHEMAS.md#auditpage)
- **UI block** · [`AdminTable`](WIRE_SCHEMAS.md#admintable)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `entity` | `string` hoặc `null` | Không | Mặc định `null` | Loại tài nguyên dùng để lọc audit. |
| `entity_id` | `string (uuid)` hoặc `null` | Không | Mặc định `null` | UUID tài nguyên audit. Cần đi kèm entity và Ref đúng loại. |
| `action` | `string` hoặc `null` | Không | Mặc định `null` | Mã thao tác audit cần lọc. |
| `time_from` | `string (date-time)` hoặc `null` | Không | Mặc định `null` | Biên đầu của cửa sổ báo cáo. |
| `time_to` | `string (date-time)` hoặc `null` | Không | Mặc định `null` | Biên cuối của cửa sổ báo cáo, loại trừ mốc này. |
| `cursor` | `string` hoặc `null` | Không | Mặc định `null` | Cursor do lần đọc trước trả về. |
| `limit` | `integer` | Không | Mặc định `10`<br>Min `1`<br>Max `20` | Số bản ghi tối đa của một trang. |

### Admin propose_create_venue

Đề xuất tạo sân với tên, địa chỉ và thành phố.

- **Backend operation** · [`createVenue`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#createvenue)
- **Model data** · [`ProposalOutput`](TOOL_OUTPUT_SCHEMAS.md#proposaloutput)
- **UI block** · [`ConfirmAction`](WIRE_SCHEMAS.md#confirmaction)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `name` | `string` | Có | — | Tên dùng để hiển thị hoặc nhận diện đối tượng trong schema cha. |
| `address` | `string` | Có | — | Địa chỉ sân. |
| `city` | `string` | Có | Max length `100` | Thành phố của sân hoặc bộ lọc thành phố cho tìm kiếm. |

### Admin propose_update_venue

Đề xuất cập nhật các trường được chọn của sân.

- **Backend operation** · [`updateVenue`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#updatevenue)
- **Model data** · [`ProposalOutput`](TOOL_OUTPUT_SCHEMAS.md#proposaloutput)
- **UI block** · [`ConfirmAction`](WIRE_SCHEMAS.md#confirmaction)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `venue_id` | `string (uuid)` | Có | — | UUID sân. |
| `name` | `string` hoặc `null` | Không | Mặc định `null` | Tên dùng để hiển thị hoặc nhận diện đối tượng trong schema cha. |
| `address` | `string` hoặc `null` | Không | Mặc định `null` | Địa chỉ sân. |
| `city` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Max length `100`) | Thành phố của sân hoặc bộ lọc thành phố cho tìm kiếm. |
| `district` | `string` hoặc `null` | Không | Mặc định `null` | Quận hoặc huyện của sân. |
| `lat` | `number` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min `-90`<br>Max `90`) | Vĩ độ của sân. |
| `lng` | `number` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min `-180`<br>Max `180`) | Kinh độ của sân. |
| `rules` | `string` hoặc `null` | Không | Mặc định `null` | Nội quy sân. |

### Admin propose_update_event

Đề xuất sửa sự kiện DRAFT hoặc PUBLISHED; chỉ gửi trường admin yêu cầu đổi.

- **Backend operation** · [`updateEvent`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#updateevent)
- **Model data** · [`ProposalOutput`](TOOL_OUTPUT_SCHEMAS.md#proposaloutput)
- **UI block** · [`ConfirmAction`](WIRE_SCHEMAS.md#confirmaction)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `event_id` | `string (uuid)` | Có | — | UUID sự kiện. |
| `title` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min length `1`<br>Max length `200`) | Tiêu đề sự kiện. |
| `category` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Giá trị `["FOOTBALL", "CONCERT"]`) | Loại sự kiện. |
| `description` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Max length `2000`) | Mô tả sự kiện. |
| `max_tickets_per_order` | `integer` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min `1`<br>Max `20`) | Số vé tối đa một đơn của sự kiện. |
| `seat_layout_id` | `string (uuid)` hoặc `null` | Không | Mặc định `null` | UUID phiên bản seat layout được chọn. |
| `home_team` | `string` hoặc `null` | Không | Mặc định `null` | Tên đội chủ nhà của trận đấu. |
| `away_team` | `string` hoặc `null` | Không | Mặc định `null` | Tên đội khách của trận đấu. |
| `league` | `string` hoặc `null` | Không | Mặc định `null` | Tên giải đấu. |
| `round` | `string` hoặc `null` | Không | Mặc định `null` | Tên vòng đấu. |
| `poster_mobile_url` | `string (uri)` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min length `1`) | URL HTTP(S) của ảnh poster mobile. |
| `poster_desktop_url` | `string (uri)` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min length `1`) | URL HTTP(S) của ảnh poster desktop. |

### Admin propose_update_showtime

Đề xuất sửa suất DRAFT hoặc SCHEDULED chưa mở bán. Dùng event_id từ sự kiện chứa suất.

- **Backend operation** · [`updateShowtime`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#updateshowtime)
- **Model data** · [`ProposalOutput`](TOOL_OUTPUT_SCHEMAS.md#proposaloutput)
- **UI block** · [`ConfirmAction`](WIRE_SCHEMAS.md#confirmaction)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `event_id` | `string (uuid)` | Có | — | UUID sự kiện. |
| `showtime_id` | `string (uuid)` | Có | — | UUID suất diễn. |
| `seat_layout_id` | `string (uuid)` hoặc `null` | Không | Mặc định `null` | UUID phiên bản seat layout được chọn. |
| `starts_at` | `string (date-time)` hoặc `null` | Không | Mặc định `null` | Thời điểm bắt đầu suất. |
| `ends_at` | `string (date-time)` hoặc `null` | Không | Mặc định `null` | Thời điểm kết thúc suất. |
| `sale_opens_at` | `string (date-time)` hoặc `null` | Không | Mặc định `null` | Mốc mở bán của suất. |
| `sale_closes_at` | `string (date-time)` hoặc `null` | Không | Mặc định `null` | Mốc đóng bán của suất. |

### Admin propose_update_price_tiers

Đề xuất thay toàn bộ danh sách hạng vé. Giữ ID hạng cũ khi đổi tên.

- **Backend operation** · [`putPriceTiers`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#putpricetiers)
- **Model data** · [`ProposalOutput`](TOOL_OUTPUT_SCHEMAS.md#proposaloutput)
- **UI block** · [`ConfirmAction`](WIRE_SCHEMAS.md#confirmaction)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `event_id` | `string (uuid)` | Có | — | UUID sự kiện. |
| `tiers` | `array` · [`PriceTierInput`](#admin-propose_update_price_tiers-pricetierinput) | Có | — | Danh sách cấu hình hạng vé. |

#### Admin propose_update_price_tiers PriceTierInput

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `id` | `string (uuid)` hoặc `null` | Không | Mặc định `null` | UUID tài nguyên theo schema cha. Với hạng giá đã tồn tại, dùng ID cũ để nhận diện cùng hạng. |
| `name` | `string` | Có | Min length `1`<br>Max length `200` | Tên dùng để hiển thị hoặc nhận diện đối tượng trong schema cha. |
| `price` | `integer` | Có | Min `0`<br>Max `4611686018427387` | Giá vé tính bằng số nguyên VND. |
| `color` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Pattern `"^#[0-9A-Fa-f]{6}$"`) | Màu hiển thị hạng vé theo mã hex. |

### Admin propose_add_tier_price

Đề xuất thêm phiên bản giá VND cho hạng vé, có thể hẹn giờ hiệu lực.

- **Backend operation** · [`addSkuPrice`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#addskuprice)
- **Model data** · [`ProposalOutput`](TOOL_OUTPUT_SCHEMAS.md#proposaloutput)
- **UI block** · [`ConfirmAction`](WIRE_SCHEMAS.md#confirmaction)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `event_id` | `string (uuid)` | Có | — | UUID sự kiện. |
| `tier_id` | `string (uuid)` | Có | — | UUID hạng cần thêm phiên bản giá. |
| `price` | `integer` | Có | Min `0`<br>Max `4611686018427387` | Giá vé tính bằng số nguyên VND. |
| `effective_from` | `string (date-time)` hoặc `null` | Không | Mặc định `null` | Mốc phiên bản giá bắt đầu có hiệu lực. |
| `reason` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Max length `500`) | Lý do thao tác. |

### Admin propose_update_zone_prices

Đề xuất thay toàn bộ cấu hình khu đã xem trước bằng get_zone_prices_preview trong lượt này.

- **Backend operation** · [`putZonePrices`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#putzoneprices)
- **Model data** · [`ProposalOutput`](TOOL_OUTPUT_SCHEMAS.md#proposaloutput)
- **UI block** · [`ConfirmAction`](WIRE_SCHEMAS.md#confirmaction)

**Runtime rules** · Assignment phải khớp preview hợp lệ trong cùng turn. Backend vẫn kiểm ràng buộc layout và hạng ở mutation.

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `event_id` | `string (uuid)` | Có | — | UUID sự kiện. |
| `assignments` | `array` · [`ZonePriceInput`](#admin-propose_update_zone_prices-zonepriceinput) | Có | — | Các hạng được gán cho khu. Schema phần tử xác định dùng UUID hay mã khu. |

#### Admin propose_update_zone_prices ZonePriceInput

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `zone_id` | `string (uuid)` | Có | — | UUID khu. |
| `price_tier_id` | `string (uuid)` | Có | — | UUID hạng vé gán cho khu. |
| `display_name` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min length `1`<br>Max length `200`) | Tên hiển thị riêng của khu. |

### Admin propose_create_event

Đề xuất tạo sự kiện DRAFT. Nếu admin đã điền form thì gọi không cần tham số.
Poster dùng URL HTTP(S).

- **Backend operation** · [`createEvent`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#createevent)
- **Model data** · [`ProposalOutput`](TOOL_OUTPUT_SCHEMAS.md#proposaloutput)
- **UI block** · [`ConfirmAction`](WIRE_SCHEMAS.md#confirmaction)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `title` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min length `1`<br>Max length `200`) | Tiêu đề sự kiện. |
| `category` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Giá trị `["FOOTBALL", "CONCERT"]`) | Loại sự kiện. |
| `description` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Max length `2000`) | Mô tả sự kiện. |
| `max_tickets_per_order` | `integer` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min `1`<br>Max `20`) | Số vé tối đa một đơn của sự kiện. |
| `seat_layout_id` | `string (uuid)` hoặc `null` | Không | Mặc định `null` | UUID phiên bản seat layout được chọn. |
| `home_team` | `string` hoặc `null` | Không | Mặc định `null` | Tên đội chủ nhà của trận đấu. |
| `away_team` | `string` hoặc `null` | Không | Mặc định `null` | Tên đội khách của trận đấu. |
| `league` | `string` hoặc `null` | Không | Mặc định `null` | Tên giải đấu. |
| `round` | `string` hoặc `null` | Không | Mặc định `null` | Tên vòng đấu. |
| `poster_mobile_url` | `string (uri)` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min length `1`) | URL HTTP(S) của ảnh poster mobile. |
| `poster_desktop_url` | `string (uri)` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min length `1`) | URL HTTP(S) của ảnh poster desktop. |

### Admin propose_create_showtime

Đề xuất tạo suất. Nếu admin đã điền form thì gọi không cần tham số.
Nếu chưa, cần sale_opens_at < sale_closes_at ≤ starts_at < ends_at và layout PUBLISHED.

- **Backend operation** · [`createShowtime`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#createshowtime)
- **Model data** · [`ProposalOutput`](TOOL_OUTPUT_SCHEMAS.md#proposaloutput)
- **UI block** · [`ConfirmAction`](WIRE_SCHEMAS.md#confirmaction)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `event_id` | `string (uuid)` hoặc `null` | Không | Mặc định `null` | UUID sự kiện. |
| `layout_id` | `string (uuid)` hoặc `null` | Không | Mặc định `null` | UUID phiên bản layout đã biết. |
| `starts_at` | `string (date-time)` hoặc `null` | Không | Mặc định `null` | Thời điểm bắt đầu suất. |
| `ends_at` | `string (date-time)` hoặc `null` | Không | Mặc định `null` | Thời điểm kết thúc suất. |
| `sale_opens_at` | `string (date-time)` hoặc `null` | Không | Mặc định `null` | Mốc mở bán của suất. |
| `sale_closes_at` | `string (date-time)` hoặc `null` | Không | Mặc định `null` | Mốc đóng bán của suất. |

### Admin propose_publish_event

Kiểm tra điều kiện và đề xuất công bố sự kiện DRAFT.

- **Backend operation** · [`publishEvent`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#publishevent)
- **Model data** · [`ProposalOutput`](TOOL_OUTPUT_SCHEMAS.md#proposaloutput)
- **UI block** · [`ConfirmAction`](WIRE_SCHEMAS.md#confirmaction), [`PublishCheck`](WIRE_SCHEMAS.md#publishcheck). Có thể nhận `PublishCheck` khi chưa đủ điều kiện công bố.

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `event_id` | `string (uuid)` | Có | — | UUID sự kiện. |

### Admin propose_block_seats

Đề xuất khóa ghế (cần lý do).

- **Backend operation** · [`blockSeats`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#blockseats)
- **Model data** · [`ProposalOutput`](TOOL_OUTPUT_SCHEMAS.md#proposaloutput)
- **UI block** · [`ConfirmAction`](WIRE_SCHEMAS.md#confirmaction)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `showtime_id` | `string (uuid)` | Có | — | UUID suất diễn. |
| `seat_ids` | `array` · `string (uuid)` | Có | Min items `1`<br>Max items `200` | Danh sách UUID ghế trong scope khu/suất. |
| `reason` | `string` | Có | Min length `1`<br>Max length `1000` | Lý do thao tác. |

### Admin propose_unblock_seats

Đề xuất mở khóa ghế.

- **Backend operation** · [`unblockSeats`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#unblockseats)
- **Model data** · [`ProposalOutput`](TOOL_OUTPUT_SCHEMAS.md#proposaloutput)
- **UI block** · [`ConfirmAction`](WIRE_SCHEMAS.md#confirmaction)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `showtime_id` | `string (uuid)` | Có | — | UUID suất diễn. |
| `seat_ids` | `array` · `string (uuid)` | Có | Min items `1`<br>Max items `200` | Danh sách UUID ghế trong scope khu/suất. |

### Admin propose_admin_resend_ticket

Đề xuất gửi lại vé ISSUED tới email đã lưu, TTL 10 phút; chỉ gửi sau xác nhận.

- **Backend operation** · [`adminResendTicket`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#adminresendticket)
- **Model data** · [`ProposalOutput`](TOOL_OUTPUT_SCHEMAS.md#proposaloutput)
- **UI block** · [`ConfirmAction`](WIRE_SCHEMAS.md#confirmaction)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `ticket_id` | `string (uuid)` | Có | — | UUID vé đã chọn. |

### Admin confirm_pending_action

Gọi khi người dùng đồng ý rõ ràng với thẻ xác nhận đang hiện ("ok", "chốt", "lấy luôn").
Phải là tool đầu tiên của lượt. Câu mơ hồ thì hỏi lại, không gọi.

- **Backend operation** · Do proposal đang hiển thị quyết định.
- **Model data** · [`ConfirmOutput`](TOOL_OUTPUT_SCHEMAS.md#confirmoutput)
- **UI block** · [`ActionResult`](WIRE_SCHEMAS.md#actionresult), [`ConfirmAction`](WIRE_SCHEMAS.md#confirmaction), [`PublishCheck`](WIRE_SCHEMAS.md#publishcheck), [`ShowtimeDraftForm`](WIRE_SCHEMAS.md#showtimedraftform), [`EventPricingForm`](WIRE_SCHEMAS.md#eventpricingform). Block bổ sung tùy operation và trạng thái thực thi.

**Runtime rules** · Phải là tool call đầu, khớp ID/version của thẻ, và không yêu cầu nhập form hoặc phrase qua UI.

**Input** · `{}`

### Admin reject_pending_action

Gọi khi người dùng từ chối thẻ xác nhận đang hiện ("thôi", "bỏ đi").

- **Backend operation** · Do proposal đang hiển thị quyết định.
- **Model data** · [`RejectOutput`](TOOL_OUTPUT_SCHEMAS.md#rejectoutput)
- **UI block** · —

**Runtime rules** · Phải là tool call đầu và khớp ID/version của proposal đang chờ.

**Input** · `{}`

### Admin get_seatmap

Xem tối đa 60 ghế với mọi trạng thái trong một khu của suất công khai. Nếu bị cắt, chọn hàng.

- **Backend operation** · [`getSeatmap`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#getseatmap)
- **Model data** · [`AdminSeatMapOutput`](TOOL_OUTPUT_SCHEMAS.md#adminseatmapoutput)
- **UI block** · [`SeatMap`](WIRE_SCHEMAS.md#seatmap)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `showtime_id` | `string (uuid)` | Có | — | UUID suất diễn. |
| `zone_id` | `string (uuid)` | Có | — | UUID khu. |
| `row` | `string` hoặc `null` | Không | Mặc định `null` | Tên hoặc mã hàng dùng để lọc ghế trong khu. |

### Admin propose_cancel_event

Đề xuất huỷ sự kiện chưa mở bán. Admin gõ lại tên sự kiện trên thẻ.

- **Backend operation** · [`cancelEvent`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#cancelevent)
- **Model data** · [`ProposalOutput`](TOOL_OUTPUT_SCHEMAS.md#proposaloutput)
- **UI block** · [`ConfirmAction`](WIRE_SCHEMAS.md#confirmaction)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `event_id` | `string (uuid)` | Có | — | UUID sự kiện. |
| `reason` | `string` | Có | Min length `3`<br>Max length `500` | Lý do thao tác. |

### Admin propose_cancel_showtime

Đề xuất huỷ suất chưa mở bán. Admin gõ lại giờ suất trên thẻ.

- **Backend operation** · [`cancelShowtime`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#cancelshowtime)
- **Model data** · [`ProposalOutput`](TOOL_OUTPUT_SCHEMAS.md#proposaloutput)
- **UI block** · [`ConfirmAction`](WIRE_SCHEMAS.md#confirmaction)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `event_id` | `string (uuid)` | Có | — | UUID sự kiện. |
| `showtime_id` | `string (uuid)` | Có | — | UUID suất diễn. |
| `reason` | `string` | Có | Min length `3`<br>Max length `500` | Lý do thao tác. |

### Admin propose_seat_layout

Xem trước SVG đính kèm, rồi đề xuất lưu sơ đồ. Dùng upload_ids theo thứ tự đính kèm.
Khi admin đã điền form, code dùng dữ liệu từ form. Sân mới chưa điền form cần tên, địa chỉ và thành phố.

- **Backend operation** · [`completeVenueImport`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#completevenueimport)
- **Model data** · [`ProposalOutput`](TOOL_OUTPUT_SCHEMAS.md#proposaloutput)
- **UI block** · [`ConfirmAction`](WIRE_SCHEMAS.md#confirmaction), [`VenueImportPreview`](WIRE_SCHEMAS.md#venueimportpreview). Preview được dựng riêng khi đã chạy bước kiểm tra dữ liệu nhập.

**Runtime rules** · Dùng `overview_id` với `venue_id` đã biết và tối thiểu một file. Không có `overview_id` thì cần tối thiểu hai file. Khi có `venue_draft` từ form, `upload_ids` phải giữ đúng thứ tự (`OVERVIEW` trước, sau đó các `SEAT_LAYOUT`), và nếu truyền `seat_map_types` thì số phần tử phải bằng `len(upload_ids) - 1`. Tool tạo hoặc chỉnh draft nhập, upload và preview trước khi lưu proposal.

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `upload_ids` | `array` · `string (uuid)` | Có | Min items `1`<br>Max items `4` | Upload SVG theo thứ tự đính kèm. Khi dùng draft kèm upload, phải khớp tập upload của message. |
| `layout_name` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min length `1`<br>Max length `200`) | Tên layout cần hiển thị hoặc lưu. |
| `layout_type` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Giá trị `["FOOTBALL", "CONCERT"]`) | Loại layout cần tìm hoặc chuẩn bị. |
| `venue_id` | `string (uuid)` hoặc `null` | Không | Mặc định `null` | UUID sân. |
| `overview_id` | `string (uuid)` hoặc `null` | Không | Mặc định `null` | UUID bản nền đã chọn, yêu cầu đi cùng venue hiện có. |
| `venue_name` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min length `1`<br>Max length `200`) | Tên sân cần tạo trong luồng nhập layout. |
| `address` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Max length `500`) | Địa chỉ sân. |
| `city` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Max length `100`) | Thành phố của sân hoặc bộ lọc thành phố cho tìm kiếm. |
| `district` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Max length `100`) | Quận hoặc huyện của sân. |

### Admin propose_update_event_visibility

Đề xuất ẩn hoặc hiển thị sự kiện đã công bố.

- **Backend operation** · [`updateEventVisibility`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#updateeventvisibility)
- **Model data** · [`ProposalOutput`](TOOL_OUTPUT_SCHEMAS.md#proposaloutput)
- **UI block** · [`ConfirmAction`](WIRE_SCHEMAS.md#confirmaction)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `event_id` | `string (uuid)` | Có | — | UUID sự kiện. |
| `visible` | `boolean` | Có | — | Trạng thái hiển thị công khai cần áp dụng cho event. |
| `reason` | `string` | Có | Min length `3`<br>Max length `500` | Lý do thao tác. |

### Admin propose_update_zone_sales

Đề xuất bật hoặc tắt bán một hay nhiều khu của sự kiện DRAFT.

- **Backend operation** · [`updateZoneSales`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#updatezonesales)
- **Model data** · [`ProposalOutput`](TOOL_OUTPUT_SCHEMAS.md#proposaloutput)
- **UI block** · [`ConfirmAction`](WIRE_SCHEMAS.md#confirmaction)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `event_id` | `string (uuid)` | Có | — | UUID sự kiện. |
| `zone_ids` | `array` · `string (uuid)` | Có | Min items `1`<br>Max items `200` | Danh sách UUID khu trong scope event/layout. |
| `sales_enabled` | `boolean` | Có | — | Giá trị bật hoặc tắt bán cần áp dụng. |

### Admin start_new_venue

Mở form khi admin muốn tạo sân chưa có trong list_venues. Chỉ điền thông tin đã biết, không tự bịa địa chỉ.

- **Backend operation** · Điều phối nội bộ.
- **Model data** · [`VenuePrefillOutput`](TOOL_OUTPUT_SCHEMAS.md#venueprefilloutput)
- **UI block** · [`VenueForm`](WIRE_SCHEMAS.md#venueform)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `name` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min length `1`<br>Max length `200`) | Tên dùng để hiển thị hoặc nhận diện đối tượng trong schema cha. |
| `city` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min length `1`<br>Max length `100`) | Thành phố của sân hoặc bộ lọc thành phố cho tìm kiếm. |
| `layout_name` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min length `1`<br>Max length `200`) | Tên layout cần hiển thị hoặc lưu. |
| `layout_type` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Giá trị `["FOOTBALL", "CONCERT"]`) | Loại layout cần tìm hoặc chuẩn bị. |
| `upload_ids` | `array` · `string (uuid)` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Max items `4`) | Danh sách UUID của upload đã xuất hiện trong hội thoại. |

### Admin start_new_event

Mở form khi admin muốn tạo sự kiện. Điền thông tin admin đã nói, không tự bịa.

- **Backend operation** · [`getSeatLayout`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#getseatlayout)
- **Model data** · [`FormOpenedOutput`](TOOL_OUTPUT_SCHEMAS.md#formopenedoutput)
- **UI block** · [`EventForm`](WIRE_SCHEMAS.md#eventform)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `category` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Giá trị `["FOOTBALL", "CONCERT"]`) | Loại sự kiện. |
| `title` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min length `1`<br>Max length `200`) | Tiêu đề sự kiện. |
| `home_team` | `string` hoặc `null` | Không | Mặc định `null` | Tên đội chủ nhà của trận đấu. |
| `away_team` | `string` hoặc `null` | Không | Mặc định `null` | Tên đội khách của trận đấu. |
| `league` | `string` hoặc `null` | Không | Mặc định `null` | Tên giải đấu. |
| `round` | `string` hoặc `null` | Không | Mặc định `null` | Tên vòng đấu. |
| `max_tickets_per_order` | `integer` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min `1`<br>Max `20`) | Số vé tối đa một đơn của sự kiện. |
| `seat_layout_id` | `string (uuid)` hoặc `null` | Không | Mặc định `null` | UUID phiên bản seat layout được chọn. |

### Admin start_new_showtime

Mở form khi admin muốn tạo suất. Điền giờ admin đã nói, không tự bịa.

- **Backend operation** · [`getAdminEvent`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#getadminevent)
- **Model data** · [`FormOpenedOutput`](TOOL_OUTPUT_SCHEMAS.md#formopenedoutput)
- **UI block** · [`ShowtimeDraftForm`](WIRE_SCHEMAS.md#showtimedraftform)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `event_id` | `string (uuid)` | Có | — | UUID sự kiện. |
| `starts_at` | `string (date-time)` hoặc `null` | Không | Mặc định `null` | Thời điểm bắt đầu suất. |
| `ends_at` | `string (date-time)` hoặc `null` | Không | Mặc định `null` | Thời điểm kết thúc suất. |
| `sale_opens_at` | `string (date-time)` hoặc `null` | Không | Mặc định `null` | Mốc mở bán của suất. |
| `sale_closes_at` | `string (date-time)` hoặc `null` | Không | Mặc định `null` | Mốc đóng bán của suất. |

### Admin start_event_pricing

Mở form mới với gợi ý của admin, kể cả khi đang có form giá mở và admin nhắn chỉnh.
Dùng assignments cho mã khu cụ thể, zone_rules cho khán đài, tầng, gần sân, mã chứa chữ hoặc loại khu.
Mỗi rule có ít nhất một điều kiện; các điều kiện cùng đúng, rule trước thắng rule sau.
Khi admin nói "còn lại" hoặc "các khu khác", phải đặt default_tier.
Ví dụ "VIP01, VIP02 giá 1 triệu, còn lại NORMAL 500k": khai báo hai hạng VIP và NORMAL
trong tiers, gán VIP01 và VIP02 vào VIP qua assignments, đặt default_tier="NORMAL".
Ví dụ "gần sân VIP, còn lại NORMAL": zone_rules=[{"tier_name":"VIP","near_field":true}],
default_tier="NORMAL". Code dùng tầng hoặc bounds để chọn khu; không hỏi lại khi sơ đồ có dữ liệu.
Khi admin nói "gán giúp" hoặc "tự gán" và đã có hạng, tự gán ngay, không hỏi lại.
Bỏ tiers nếu giữ tên và giá cũ. Gán hạng đắt nhất cho near_field, hạng rẻ nhất làm default_tier.
Nếu nhiều hạng cùng giá cao nhất, chia các khu near_field theo khán đài.
Ví dụ Mỹ Đình: VIP 1 và VIP 2 cùng 1 triệu, NORMAL 500.000. Gửi hai rule near_field=true,
VIP 1 với stands=["A","B"], VIP 2 với stands=["C","D"], và default_tier="NORMAL".
Nói ngắn cách gán đã điền trong form sau khi tool thành công.

- **Backend operation** · [`getAdminEvent`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#getadminevent)
- **Model data** · [`FormOpenedOutput`](TOOL_OUTPUT_SCHEMAS.md#formopenedoutput)
- **UI block** · [`EventPricingForm`](WIRE_SCHEMAS.md#eventpricingform)

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `event_id` | `string (uuid)` | Có | — | UUID sự kiện. |
| `tiers` | `array` · [`PricingTier`](#admin-start_event_pricing-pricingtier) hoặc `null` | Không | Mặc định `null` | Danh sách cấu hình hạng vé. |
| `assignments` | `array` · [`ZoneTierSuggestion`](#admin-start_event_pricing-zonetiersuggestion) hoặc `null` | Không | Mặc định `null` | Các hạng được gán cho khu. Schema phần tử xác định dùng UUID hay mã khu. |
| `disabled_zone_codes` | `array` · `string` hoặc `null` | Không | Mặc định `null` | Mã khu đề xuất tắt bán khi event còn DRAFT. |
| `zone_rules` | `array` · [`ZoneRule`](#admin-start_event_pricing-zonerule) hoặc `null` | Không | Mặc định `null` | Danh sách tiêu chí có thứ tự để gán giá theo thuộc tính khu. |
| `default_tier` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min length `1`<br>Max length `200`) | Tên hạng dùng cho các khu chưa được gán. |

#### Admin start_event_pricing PricingTier

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `name` | `string` | Có | Min length `1`<br>Max length `200` | Tên dùng để hiển thị hoặc nhận diện đối tượng trong schema cha. |
| `price` | `integer` | Có | Max `4611686018427387`<br>Min (loại trừ) `0` | Giá vé tính bằng số nguyên VND. |
| `color` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Pattern `"^#[0-9A-Fa-f]{6}$"`) | Màu hiển thị hạng vé theo mã hex. |

#### Admin start_event_pricing ZoneRule

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `tier_name` | `string` | Có | Min length `1`<br>Max length `200` | Tên hạng dùng trong rule hoặc assignment theo khu. |
| `stands` | `array` · `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Phần tử (Min length `1`<br>Max length `200`)) | Danh sách mã khán đài dùng để khớp khu. |
| `levels` | `array` · `integer` hoặc `null` | Không | Mặc định `null` | Danh sách tầng dùng để khớp khu. |
| `code_contains` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Min length `1`<br>Max length `200`) | Chuỗi con cần xuất hiện trong mã khu, không phân biệt hoa thường. |
| `near_field` | `boolean` hoặc `null` | Không | Mặc định `null` | Khớp nhóm khu gần sân hoặc xa sân đã được Agent phân loại. |
| `kind` | `string` hoặc `null` | Không | Mặc định `null`<br>anyOf #1 (Giá trị `["SEATED", "STANDING"]`) | Loại khu ngồi hoặc đứng dùng để lọc rule. |

#### Admin start_event_pricing ZoneTierSuggestion

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `zone_code` | `string` | Có | Min length `1`<br>Max length `200` | Mã hiển thị của khu trong layout. |
| `tier_name` | `string` | Có | Min length `1`<br>Max length `200` | Tên hạng dùng trong rule hoặc assignment theo khu. |

### Admin propose_event_pricing

Đề xuất cấu hình giá gộp sau khi admin gửi form của đúng sự kiện.

- **Backend operation** · [`putPriceTiers`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#putpricetiers), [`putZonePrices`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#putzoneprices), [`updateZoneSales`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#updatezonesales)
- **Model data** · [`ProposalOutput`](TOOL_OUTPUT_SCHEMAS.md#proposaloutput)
- **UI block** · [`ConfirmAction`](WIRE_SCHEMAS.md#confirmaction)

**Runtime rules** · Tool chỉ nhận `event_id` và bắt buộc dùng `pricing_draft` đã gửi qua context của đúng sự kiện đó (thiếu hoặc lệch `event_id` trả `FORM_REQUIRED`); tham số ngôn ngữ tự nhiên và `zone_rules` thuộc về `start_event_pricing`. Các bước mutation thực thi sau confirm và có thể hoàn tất một phần.

**Input** · `object` · Additional properties `false`

| Field | Type | Required | Constraints | Description |
| --- | --- | --- | --- | --- |
| `event_id` | `string (uuid)` | Có | — | UUID sự kiện. |
