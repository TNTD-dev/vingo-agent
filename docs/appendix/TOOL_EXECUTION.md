# Tool Execution Appendix

Tra các tool model có thể gọi, operation Backend tương ứng, điều kiện confirm và hành vi lookup. Sơ đồ tổng thể nằm trong [Agent Architecture](../ARCHITECTURE.md). Những tình huống cần kiểm tra cả Browser và Backend nằm trong [Critical Flows Appendix](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/system/appendix/CRITICAL_FLOWS.md#retry-after-chat-confirmation).

Mỗi tool có description, input schema, model output và UI block trong [Tool Schemas](TOOL_SCHEMAS.md). Các projection dùng chung nằm trong [Tool Output Schemas](TOOL_OUTPUT_SCHEMAS.md).

## How to Read the Registry

Registry có **17 tên tool cho BUYER** và **43 tên tool cho ADMIN** trước khi áp `AGENT_DISABLED_TOOLS`. Số này đếm tool theo role, còn Backend operation được đếm theo allowlist HTTP. Một tool có thể gọi nhiều operation, hoặc dựng block/đọc dữ liệu cục bộ. `get_seatmap` là cùng tên đăng ký nhưng có handler và projection riêng theo role.

`AGENT_DISABLED_TOOLS` nhận tên model thấy, ngăn đăng ký các tool đó. Proposal đã được tạo còn qua kiểm tra tên tool ở confirm và execution. Backend vẫn kiểm phiên, role và ownership cho request nhận được. Registry là danh sách khả năng của baseline hiện tại. Việc phát hành từng khả năng còn phụ thuộc cấu hình và kiểm thử môi trường.

## Tools by Role

Các danh sách dưới đây bao gồm tool đọc, mở form và quyết định. Tool tạo proposal nằm trong các bảng operation ở phần sau.

### Buyer Read Tools

| Tool | Primary Backend operation | Behavior |
| --- | --- | --- |
| `search_events` | `searchEvents` | Tìm theo bộ lọc, sort và cursor, đăng ký event references. |
| `get_event` | `getEvent` | Đọc sự kiện, sân, hạng giá và giới hạn vé. |
| `list_event_showtimes` | `listEventShowtimes` | Đọc các suất, cửa sổ bán và trạng thái còn vé. |
| `get_availability` | `getAvailability` | Đọc khu, giá và số lượng. Có thể dựng block để Web hiển thị sơ đồ. |
| `get_seatmap` | `getSeatmap` | Đọc ghế trống trong khu được chọn, tối đa 60 ghế theo projection. |
| `suggest_seats` | `suggestSeats` | Gợi ý từ 1 đến 10 ghế trong khu ngồi đã chọn. Production hold vẫn kiểm lại tồn kho. |
| `get_me` | `getMe` | Trả cờ profile cần thiết cho câu trả lời về hồ sơ. |
| `list_my_orders` | `listMyOrders` | Đọc order của người dùng hiện tại, có trạng thái và cursor. |
| `get_order` | `getOrder` | Tra trạng thái theo order đã chọn hoặc mã có thể phân giải. |
| `get_payment` | `getPayment` | Đọc payment gần nhất của order, dùng với trạng thái order khi xác minh thanh toán. |
| `list_my_tickets` | `listMyTickets` | Đọc vé sắp tới hoặc vé cũ. Projection cho model giữ facts cần thiết; UI block phục vụ thao tác vé. |

### Admin Read Tools

| Tool | Primary Backend operation | Behavior |
| --- | --- | --- |
| `get_admin_dashboard` | `getAdminDashboard` | Tổng quan và chuỗi ngày/tháng giờ Việt Nam. |
| `query_metric` | `queryMetric` | Kết quả tổng cho metric và khoảng thời gian. |
| `list_metrics` | Local | Danh mục metric có thể query và định nghĩa hiển thị. |
| `list_venues`, `get_admin_venue` | `listVenues`, `getAdminVenue` | Tìm sân và đọc venue đã chọn. |
| `list_seat_layouts`, `get_seat_layout` | `listSeatLayouts`, `getSeatLayout` | Đọc phiên bản layout, khu và sức chứa. Projection layout không có SVG. |
| `get_seat_layout_zone`, `get_admin_layout_tree` | `getSeatLayoutZone`, `getAdminLayoutTree` | Đọc cấu trúc khu, hàng ghế hoặc cây phiên bản layout. |
| `get_seatmap` | `getSeatmap` | Handler Admin cho phép đọc mọi trạng thái ghế trong khu của suất công khai, có giới hạn 60 ghế. |
| `list_admin_events`, `get_admin_event` | `listAdminEvents`, `getAdminEvent` | Đọc event ở các trạng thái, gồm `DRAFT`, suất và layout liên quan. |
| `get_zone_prices_preview` | `previewZonePrices` | Preview gán hạng theo khu và số SKU. Đây là phép đọc/preview dù HTTP method là POST. |
| `admin_list_tickets` | `adminListTickets` | Lọc vé theo nghiệp vụ, projection không chứa QR/contact. |
| `admin_list_orders`, `admin_get_order` | `adminListOrders`, `adminGetOrder` | Tra đơn, payment và trạng thái cần review. Chi tiết nhạy cảm và resolve review đi qua Admin Portal. |
| `list_showtime_checkins` | `listShowtimeCheckins` | Lịch sử scan của suất, gồm kết quả và thời gian. |
| `list_audit_logs` | `listAuditLogs` | Audit projection. Nếu dùng entity ID, cần Ref đúng loại; projection không trả toàn bộ before/after. |

### Admin Forms and Shared Decisions

| Tool | Role | Behavior |
| --- | --- | --- |
| `start_new_venue` | ADMIN | Mở form venue và layout cho luồng nhập SVG. |
| `start_new_event` | ADMIN | Dựng event form với layout đã chọn và dữ liệu có căn cứ. |
| `start_new_showtime` | ADMIN | Dựng showtime form cho event, giờ bán và giờ diễn. |
| `start_event_pricing` | ADMIN | Dựng form hạng, giá và assignment theo khu. Dữ liệu form được validate kiểu trước khi tạo action. |
| `confirm_pending_action` | BUYER, ADMIN | Quyết định bằng text, dùng `visible_action` từ request ở tool call đầu. |
| `reject_pending_action` | BUYER, ADMIN | Từ chối thẻ visible theo cùng quy tắc ID/version và thứ tự tool call. |

Upload và chỉnh draft import được phép qua `createVenueImport`, `updateVenueImport`, `uploadVenueImportFiles`; `previewVenueImport` đọc kết quả chuẩn bị. Mutation commit layout đi qua `completeVenueImport` sau xác nhận.

## Confirmation Contract

1. Proposal lưu owner/role, operation, payload, display, version và expiry. Row lock ở conversation bảo vệ việc thay pending action cùng hội thoại.
2. Confirm qua nút gửi `action_id` trong path, `version` và `command_id` trong body; thêm `buyer` hoặc `confirm_phrase` theo thẻ. Confirm bằng text lấy ID/version từ `visible_action` đã gửi bởi client, yêu cầu khớp proposal đang chờ và là tool call đầu tiên.
3. Service khóa conversation trước, action sau, kiểm owner và role ở cả hai hàng. Kiểm version, expiry, tool switch và form/phrase. Claim cập nhật action từ `PENDING` sang `CONFIRMED` và tạo execution `RUNNING` với key UUID trong cùng transaction.
4. Gọi Backend sau commit claim. Confirm bằng nút dựng kết quả SSE từ code, không gọi LLM lần nữa. Request thua claim đọc/chờ execution đã có thay vì giành quyền ghi lại.
5. Phản hồi `ACTION_NOT_PENDING` cho thẻ cũ hoặc hết hạn; `FORM_REQUIRED` và `CONFIRM_PHRASE_REQUIRED` qua SSE refusal trong confirm. `STALE_PROPOSAL` có thể xuất hiện khi trước lúc gửi mutation, dữ liệu Backend đã đổi so với snapshot. Action hết hạn được đánh dấu trước khi trả lỗi nếu đi qua nhánh kiểm hạn của confirm.

TTL giữ chỗ của **proposal** là 5 phút, `SEAT_LAYOUT` tối đa theo policy 30 phút và các proposal thường là 10 phút. Payment và hủy đơn dùng deadline do workflow lấy từ order. TTL giữ inventory thực tế do Backend quyết định sau khi hold thành công.

## Buyer Operation Matrix

Trong các bảng dưới, `Key` cho biết Backend có nhận header `Idempotency-Key` từ Agent hay không. `RETRY`, `READ` và `NONE` là policy của `OperationSpec`. Endpoint tính từ `/api/v1`.

| Operation / Tool | Backend request | Lookup mode / Key | Recovery and confirmation |
| --- | --- | --- | --- |
| `HOLD_SEATS` / `propose_hold_seats` | `POST /showtimes/{showtime_id}/holds` | `RETRY` / Yes | Dùng lại payload và key. Kết quả có order ref; hook sau commit có thể tạo thẻ payment mới với tổng/hạn thực tế. |
| `CREATE_PAYMENT` / `propose_create_payment` | `POST /orders/{order_id}/payments` | `RETRY` / Yes | Cần buyer form từ nút. Có thể retry trong request có form. Khi mở lại conversation, policy hiện chưa tái dựng form; đọc payment/order để kiểm nếu còn `UNKNOWN`. |
| `CANCEL_ORDER` / `propose_cancel_order` | `POST /orders/{order_id}/cancel` | `READ` / No | Sau lỗi không rõ, đọc order. Chỉ `CANCELLED` thể hiện mutation đã có hiệu lực. |
| `RESEND_MY_TICKET` / `propose_resend_my_ticket` | `POST /tickets/{ticket_id}/resend` | `NONE` / No | Không tự gửi lại khi đã mất response. Thông báo đã xếp hàng chỉ dựa trên kết quả đã xác nhận. |

## Admin Operation Matrix

Mọi dòng Admin dưới đây không gửi `Idempotency-Key` tới Backend theo đăng ký HTTP hiện tại. `RETRY` dựa vào semantics endpoint hoặc snapshot check riêng của spec.

| Operation / Tool | Backend request | Lookup mode | Recovery and confirmation |
| --- | --- | --- | --- |
| `CREATE_VENUE` / `propose_create_venue` | `POST /admin/venues` | `NONE` | Khi response chưa rõ, đối chiếu catalog trước khi tạo proposal khác. |
| `UPDATE_VENUE` / `propose_update_venue` | `PATCH /admin/venues/{venue_id}` | `RETRY` | Kiểm và đối chiếu snapshot field liên quan. |
| `CREATE_EVENT` / `propose_create_event` | `POST /admin/events` | `NONE` | Khi thành công code có thể tạo bước tiếp theo cho event draft. |
| `UPDATE_EVENT` / `propose_update_event` | `PATCH /admin/events/{event_id}` | `RETRY` | Kiểm snapshot trước khi gửi, đọc lại trạng thái sau lỗi. |
| `CREATE_SHOWTIME` / `propose_create_showtime` | `POST /admin/events/{event_id}/showtimes` | `NONE` | Thành công có thể trả block tiến độ thiết lập event. |
| `UPDATE_SHOWTIME` / `propose_update_showtime` | `PATCH /admin/showtimes/{showtime_id}` | `RETRY` | Kiểm snapshot suất trong event rồi đối chiếu thay đổi đã yêu cầu. |
| `PUBLISH_EVENT` / `propose_publish_event` | `POST /admin/events/{event_id}/publish` | `RETRY` | Gửi lại thao tác publish với cùng snapshot. Backend xử lý event đã publish mà không công bố lần hai. |
| `UPDATE_PRICE_TIERS` / `propose_update_price_tiers` | `PUT /admin/events/{event_id}/price-tiers` | `RETRY` | Kiểm danh sách hạng trước/sau và áp recovery theo snapshot. |
| `ADD_TIER_PRICE` / `propose_add_tier_price` | `POST /admin/events/{event_id}/price-tiers/{tier_id}/prices` | `NONE` | Có precheck nhưng không tự append phiên bản giá lần nữa nếu response mơ hồ. |
| `UPDATE_ZONE_PRICES` / `propose_update_zone_prices` | `PUT /admin/events/{event_id}/zone-prices` | `RETRY` | Đối chiếu assignment hạng theo khu trước và sau. |
| `UPDATE_ZONE_SALES` / `propose_update_zone_sales` | `PATCH /admin/events/{event_id}/zones/sales` | `RETRY` | Đọc lại state gồm layout/khu và tập zone tắt bán. Chỉ gửi lại nếu snapshot còn phù hợp. |
| `UPDATE_EVENT_VISIBILITY` / `propose_update_event_visibility` | `PUT /admin/events/{event_id}/visibility` | `RETRY` | Đối chiếu visibility và trạng thái hiện tại. |
| `UPDATE_EVENT_PRICING` / `propose_event_pricing` | `putPriceTiers`, `putZonePrices`, `updateZoneSales` theo step | `NONE` | Multi-step workflow, kiểm snapshot rồi chạy các mutation cần thiết; sau khi xong có thể dựng `PublishCheck` hoặc gợi ý `ConfirmAction` cho `PUBLISH_EVENT`. Xem `completed_steps` và kiểm dữ liệu Backend sau lỗi. |
| `CANCEL_EVENT` / `propose_cancel_event` | `POST /admin/events/{event_id}/cancel` | `READ` | Precheck snapshot, nút cần phrase khớp. Sau response mơ hồ đọc event, chỉ chốt khi `CANCELLED`. |
| `CANCEL_SHOWTIME` / `propose_cancel_showtime` | `POST /admin/showtimes/{showtime_id}/cancel` | `READ` | Precheck suất và event, nút cần phrase khớp. Tra lại state của đúng suất. |
| `BLOCK_SEATS` / `propose_block_seats` | `POST /admin/showtimes/{showtime_id}/seats/block` | `RETRY` | Gửi cùng danh sách ghế. Backend kiểm toàn bộ và bỏ qua hàng đã đúng trạng thái đích. |
| `UNBLOCK_SEATS` / `propose_unblock_seats` | `POST /admin/showtimes/{showtime_id}/seats/unblock` | `RETRY` | Cùng cơ chế cập nhật theo trạng thái đích cho unblock. |
| `SEAT_LAYOUT` / `propose_seat_layout` | `POST /admin/venue-imports/{session_id}/complete` | `RETRY` | Gửi lại theo session/revision. Backend trả bản kết quả đã lưu nếu import đã hoàn tất. |
| `ADMIN_RESEND_TICKET` / `propose_admin_resend_ticket` | `POST /admin/tickets/{ticket_id}/resend` | `NONE` | Không resend tự động khi outcome chưa rõ. |

### Retry and Partial Result Semantics

- `RETRY` dùng payload đã lưu. Với `reconcile_retry`, nếu state đích đã có thì trả thành công, nếu vẫn đúng state trước thì có thể gửi lại, còn state khác hoặc không xác minh được thì giữ `UNKNOWN`. Các spec không có reconcile có thể dựa vào idempotency của Backend hoặc hành vi endpoint chạy lặp.
- `READ` dùng operation đọc để chứng minh kết quả, không gọi lại mutation. `NONE` giữ unknown khi chưa có kết quả xác định.
- HTTP 4xx nghiệp vụ đi vào nhánh failure khi đó là phản hồi xác định. Timeout, lỗi mạng, 5xx và payload thành công không chiếu được có thể dẫn tới `UNKNOWN`. Cấu hình và policy operation quyết định tiếp tục lookup hay dừng.
- Pricing ghép có thể gọi theo thứ tự `PRICE_TIERS`, `ZONE_PRICES`, `ZONE_SALES` tùy snapshot. Zone sales chia batch tối đa 200 ID. `completed_steps` ghi bước đã hoàn thành; bước chưa ghi vẫn có thể đã tạo thay đổi một phần trước khi lỗi. Tra Backend rồi tạo snapshot mới khi cần làm tiếp.
- Mở lại hội thoại tra execution `RUNNING` hoặc `UNKNOWN`. Execution `RUNNING` già hơn `LEASE_S` có thể chuyển `UNKNOWN` rồi tra lại theo policy. Khi lookup thành công, compare-and-set khi lưu tránh phát hook sau commit nhiều lần.

## Verification

```bash
uv run pytest tests/unit/test_registry.py tests/unit/test_action_specs.py tests/unit/test_tool_contracts.py
uv run pytest tests/integration/test_actions.py tests/integration/test_turn_routes.py
uv run python scripts/sync_contract.py ../vingo-backend/contracts/vingo-openapi.yaml
uv run python -m evals.coverage
```

Khi đổi tool, đối chiếu registry theo role, allowlist, snapshot/confirm policy, projection cho model và block Web. Sau đó kiểm nhóm eval và điều kiện local/sandbox trong [Evaluation Runbook](../ARCHITECTURE.md#evaluation-runbook).
