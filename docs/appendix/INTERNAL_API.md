# Agent Internal API

Backend chat proxy là client của hợp đồng Agent nội bộ. Các endpoint dưới `/internal/v1` nhận một `Authorization: Bearer <agent-token>` do Backend cấp. Agent xác thực HS256, `iss=vingo-backend`, `aud=vingo-agent`, UUID `sub` và `sid`, role `BUYER` hoặc `ADMIN`, TTL 300 giây và lệch đồng hồ 30 giây. Owner và role của conversation được kiểm riêng. Browser dùng nhóm [Backend Chat API](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#chat).

## HTTP Endpoints

| Method and Path | Request | Success | Error Branches |
| --- | --- | --- | --- |
| `GET /health` | Không yêu cầu token. | `200` · `{"status":"ok"}`. Handler chỉ kiểm process trả lời. | — |
| `POST /internal/v1/conversations` | Không có JSON body. Owner và role lấy từ principal. | `201` JSON [CreateConversationResponse](WIRE_SCHEMAS.md#createconversationresponse). | `401 UNAUTHORIZED`, `403 FORBIDDEN`. |
| `GET /internal/v1/conversations/{conversation_id}` | UUID trong path, không có query. | `200` JSON [ConversationView](WIRE_SCHEMAS.md#conversationview). Có thể thực hiện lookup các action chưa rõ kết quả trước khi đọc. | `401 UNAUTHORIZED`, `403 FORBIDDEN` khi role không khớp, `404 NOT_FOUND` khi ID không tồn tại hoặc khác owner, `422 VALIDATION_ERROR` cho lỗi schema. |
| `POST /internal/v1/conversations/{conversation_id}/messages` | UUID trong path, JSON [SendMessageRequest](WIRE_SCHEMAS.md#sendmessagerequest). | `200 text/event-stream` theo [Message Stream](#message-stream). | `400 VALIDATION_ERROR` khi text rỗng, ký tự điều khiển không hợp lệ hoặc upload sai; `401 UNAUTHORIZED`; `403 FORBIDDEN`; `404 NOT_FOUND`; `409 TURN_IN_PROGRESS` hoặc `IDEMPOTENCY_CONFLICT`; `413 PAYLOAD_TOO_LARGE`; `422 VALIDATION_ERROR` cho lỗi schema. |
| `POST /internal/v1/actions/{action_id}/confirm` | UUID trong path, JSON [ConfirmRequest](WIRE_SCHEMAS.md#confirmrequest). | `200 text/event-stream` theo [Confirmation Stream](#confirmation-stream). | `401 UNAUTHORIZED`; `403 FORBIDDEN`; `404 NOT_FOUND` cho conversation khác owner/thiếu; `409 ACTION_NOT_PENDING` hoặc `IDEMPOTENCY_CONFLICT`; `422 VALIDATION_ERROR`. Các refusal liên quan form/phrase có frame SSE riêng. |
| `POST /internal/v1/actions/{action_id}/reject` | UUID trong path, JSON [RejectRequest](WIRE_SCHEMAS.md#rejectrequest). | `200` JSON [RejectResponse](WIRE_SCHEMAS.md#rejectresponse) với `state=REJECTED`. | `401 UNAUTHORIZED`, `403 FORBIDDEN`, `409 ACTION_NOT_PENDING`, `422 VALIDATION_ERROR`. Service reject so `version` và state khi khóa action. |
| `GET /internal/v1/turns/{turn_id}` | UUID trong path, không có query. | `200` JSON [TurnView](WIRE_SCHEMAS.md#turnview) để tải status, text và blocks sau khi SSE đứt. | `401 UNAUTHORIZED`, `403 FORBIDDEN`, `404 NOT_FOUND`, `422 VALIDATION_ERROR`. |
| `POST /internal/v1/uploads` | `ADMIN`. Một part `file` trong `multipart/form-data`, MIME `image/svg+xml`, dung lượng tối đa 10 MiB. | `200` JSON `{upload_id: uuid, kind: "SVG", size: integer}`. Size tính theo byte, TTL 1 giờ, tối đa 8 upload còn hiệu lực mỗi owner; trùng nội dung SVG còn hạn của cùng owner trả lại `upload_id` cũ và không tốn thêm quota. | `400 VALIDATION_ERROR`, `401 UNAUTHORIZED`, `403 FORBIDDEN`, `413 PAYLOAD_TOO_LARGE`, `415 UNSUPPORTED_MEDIA_TYPE`, `429 RATE_LIMITED`. |

`GET /openapi.json` do FastAPI cung cấp. Swagger UI và ReDoc bị tắt. HTTP lỗi Agent có JSON `{status: integer, code: string, title: string}`. Lỗi parse hoặc validation của FastAPI trả `422 VALIDATION_ERROR`. Backend proxy ánh xạ mã/status sang lỗi chuẩn của Backend, vì vậy status Agent và status Web thấy có thể khác nhau.

## Message Input Rules

- `command_id` định danh lần gửi trong conversation. Dùng lại ID với payload đã chuẩn hóa khác trả `409 IDEMPOTENCY_CONFLICT`. Turn đã kết thúc có thể được phát lại, turn còn lease trả `409 TURN_IN_PROGRESS`.
- Text được trim, lọc dữ liệu nhạy cảm và giới hạn bởi `MAX_INPUT_CHARS`, mặc định 4.000. Agent bỏ qua selection chưa có ResourceRef đúng loại, đồng thời có thể phát notice cảnh báo.
- `selection_lines` chuyển lựa chọn nhiều khu từ sơ đồ Web. Runtime ghi ResourceRef cho các khu và ghế gửi lên, đưa các dòng vào context theo thứ tự request. Proposal dùng dòng đầu làm khu chính và các dòng sau trong `more_zones`, kiểm lại suất, ghế, sức chứa và giá qua Backend. Payload gửi cùng `selection` hoặc sai schema trả `422 VALIDATION_ERROR`. [SelectionLine](WIRE_SCHEMAS.md#selectionline)
- `upload_ids` tối đa bốn ID, chỉ cho Admin và kiểm mỗi ID còn hiệu lực, đúng owner, không trùng. Mỗi message chấp nhận tối đa một draft trong `venue_draft`, `event_draft`, `showtime_draft`, `pricing_draft`. Các draft chỉ dành cho Admin và có validation nghiệp vụ bổ sung ngoài JSON Schema.
- `visible_action` gửi ID và version của thẻ client đang hiển thị. Context này dùng cho quyết định bằng text khi vẫn khớp action hiện tại.

## Message Stream

Mỗi frame có dòng `event: <type>` và dòng `data: <json>`, kết thúc bằng dòng trống. JSON theo [StreamEvent](WIRE_SCHEMAS.md#streamevent). `seq` tăng từ 1 trong một lần phát. Agent gửi `Cache-Control: no-cache` và `X-Accel-Buffering: no`. Request cũ phát lại theo dữ liệu cuối đã lưu, tạo lại sequence. Client có thể tra turn hoặc gửi lại command theo quy tắc idempotency.

| Event | Payload | Behavior |
| --- | --- | --- |
| `turn.started` | `{turn_id: uuid}` | Frame đầu. |
| `progress` | `{step: SEARCHING \| READING \| PROPOSING \| EXECUTING, tool: string}` | Tiến độ gọi tool ở live turn. |
| `text.delta` | `{text: string}` | Nối vào phần text của turn. Khi replay, có thể mang toàn bộ text cuối. |
| `text.reset` | `{keep_chars: integer, reason: "MODEL_RETRY"}` | Giữ lại prefix trước model retry, sau đó nối delta mới. |
| `block` | `{type: string, payload: object}` | `type` lấy từ UI block registry. Các field của `payload` là schema [UI Block Models](WIRE_SCHEMAS.md#ui-block-models) sau khi tách `type` ra ngoài. |
| `notice` | `{level: INFO \| WARN, text: string}` | Gợi ý hoặc cảnh báo từ runtime. |
| `turn.completed` | `{status: COMPLETED \| AWAITING_CONFIRMATION}` | Kết thúc thành công ở transport. Có thể còn action chờ xác nhận. |
| `turn.failed` | `{code: string}` | Kết thúc lỗi theo runtime, ví dụ `LIMIT_EXCEEDED` hoặc `BACKEND_UNAVAILABLE`. |

`SeatMap` của Buyer được giữ lại đến cuối stream, và có thể bị bỏ khi turn tạo `ConfirmAction` cho `HOLD_SEATS`. Replay chứa block cuối đã lưu theo loại. Kết quả HTTP trước khi stream mở vẫn là JSON lỗi.

## Confirmation Stream

Confirm bằng nút kiểm owner, role, `version`, expiry và dữ liệu bổ sung từ thẻ. Request retry với cùng `command_id` có thể đọc kết quả đã lưu. Hash command tính từ action ID, version, sự có mặt của `buyer` và `confirm_phrase`. Quy tắc backend mutation, CAS và lookup nằm trong [Tool Execution](TOOL_EXECUTION.md).

Stream thành công phát `turn.started`, các `block` và `notice`, rồi `turn.completed`. `ActionResult.status` thể hiện outcome nghiệp vụ `SUCCEEDED`, `FAILED` hoặc `UNKNOWN` ngay cả khi transport phát `turn.completed`. Khi đòi buyer form hoặc confirm phrase, HTTP vẫn `200` và phát `turn.started`, `turn.failed` với `FORM_REQUIRED` hoặc `CONFIRM_PHRASE_REQUIRED`. Confirm có thể sinh `ConfirmAction` tiếp theo và kết thúc `AWAITING_CONFIRMATION`.

## History and Turn Recovery

- `ConversationView.messages[]` được xếp theo `seq` tăng dần, mỗi item là `{kind, content, seq}`. `USER` có `text` đã lọc và có thể kèm `upload_ids`. `ASSISTANT` hoặc `SYSTEM_EVENT` có thể được làm giàu bằng `blocks` và `notices` của turn. `TOOL_CALL` và `TOOL_RESULT` là các bản ghi nội bộ đã lọc, không dùng làm bong bóng chat.
- `pending_action` là `null` hoặc `{action_id: uuid, version: integer, operation: string, expires_at: date-time, display: object}`. `display` phụ thuộc operation và chỉ còn action `PENDING` chưa hết hạn.
- `TurnView` dùng `state` thay vì trường SSE `status`, và có `text` nullable cùng `blocks`. Block của message turn lưu dạng bọc `{type,payload}`, còn button confirm lưu bản phẳng có `type`. Consumer history cần đọc cả hai dạng.

## Outbound Backend Operations

Agent dùng URL cấu hình `BACKEND_URL`, token người dùng do Backend ký, path template cố định và UUID cho path variable. Client đọc yêu cầu JSON object hợp lệ. Đọc retry tối đa hai lần sau HTTP `429` hoặc `5xx` và xét `Retry-After` theo giây/ngày HTTP. Lỗi mạng trả `BACKEND_UNAVAILABLE` ngay cho caller. Draft staging và write chỉ gửi một request từ client. Recovery ở execution khác với retry ở HTTP client.

| Mode | Meaning |
| --- | --- |
| Read | Mở qua BackendClient.read, gồm cả POST preview không commit nghiệp vụ. |
| Draft | Chỉ qua stage_import để chuẩn bị venue import. |
| Write | Chỉ qua execution sau confirm. Cột Idempotency-Key cho biết Agent thực sự gửi header. |

| Operation | Request | Mode | Idempotency-Key |
| --- | --- | --- | --- |
| [`searchEvents`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#searchevents) | `GET /events` | Read | — |
| [`getEvent`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#getevent) | `GET /events/{event_id}` | Read | — |
| [`listEventShowtimes`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#listeventshowtimes) | `GET /events/{event_id}/showtimes` | Read | — |
| [`getAvailability`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#getavailability) | `GET /showtimes/{showtime_id}/availability` | Read | — |
| [`getSeatmap`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#getseatmap) | `GET /showtimes/{showtime_id}/seatmap` | Read | — |
| [`suggestSeats`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#suggestseats) | `GET /showtimes/{showtime_id}/seat-suggestions` | Read | — |
| [`getMe`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#getme) | `GET /me` | Read | — |
| [`listMyOrders`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#listmyorders) | `GET /orders` | Read | — |
| [`getOrder`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#getorder) | `GET /orders/{order_id}` | Read | — |
| [`getPayment`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#getpayment) | `GET /orders/{order_id}/payment` | Read | — |
| [`listMyTickets`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#listmytickets) | `GET /tickets` | Read | — |
| [`getAdminDashboard`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#getadmindashboard) | `GET /admin/dashboard` | Read | — |
| [`queryMetric`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#querymetric) | `GET /admin/reports/metrics` | Read | — |
| [`listVenues`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#listvenues) | `GET /admin/venues` | Read | — |
| [`getAdminVenue`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#getadminvenue) | `GET /admin/venues/{venue_id}` | Read | — |
| [`listSeatLayouts`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#listseatlayouts) | `GET /admin/venues/{venue_id}/seat-layouts` | Read | — |
| [`getSeatLayout`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#getseatlayout) | `GET /admin/seat-layouts/{layout_id}` | Read | — |
| [`getSeatLayoutZone`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#getseatlayoutzone) | `GET /admin/seat-layouts/{layout_id}/zones/{zone_id}` | Read | — |
| [`getAdminLayoutTree`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#getadminlayouttree) | `GET /admin/venues/{venue_id}/layout-tree` | Read | — |
| [`listAdminEvents`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#listadminevents) | `GET /admin/events` | Read | — |
| [`getAdminEvent`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#getadminevent) | `GET /admin/events/{event_id}` | Read | — |
| [`previewZonePrices`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#previewzoneprices) | `POST /admin/events/{event_id}/zone-prices/preview` | Read | — |
| [`previewVenueImport`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#previewvenueimport) | `POST /admin/venue-imports/{session_id}/preview` | Read | — |
| [`createVenueImport`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#createvenueimport) | `POST /admin/venue-imports` | Draft | — |
| [`updateVenueImport`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#updatevenueimport) | `PATCH /admin/venue-imports/{session_id}` | Draft | — |
| [`uploadVenueImportFiles`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#uploadvenueimportfiles) | `POST /admin/venue-imports/{session_id}/files` | Draft | — |
| [`adminListTickets`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#adminlisttickets) | `GET /admin/tickets` | Read | — |
| [`adminListOrders`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#adminlistorders) | `GET /admin/orders` | Read | — |
| [`adminGetOrder`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#admingetorder) | `GET /admin/orders/{order_id}` | Read | — |
| [`listShowtimeCheckins`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#listshowtimecheckins) | `GET /admin/showtimes/{showtime_id}/checkins` | Read | — |
| [`listAuditLogs`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#listauditlogs) | `GET /admin/audit-logs` | Read | — |
| [`holdSeats`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#holdseats) | `POST /showtimes/{showtime_id}/holds` | Write | Có |
| [`createPayment`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#createpayment) | `POST /orders/{order_id}/payments` | Write | Có |
| [`cancelOrder`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#cancelorder) | `POST /orders/{order_id}/cancel` | Write | — |
| [`resendMyTicket`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#resendmyticket) | `POST /tickets/{ticket_id}/resend` | Write | — |
| [`createEvent`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#createevent) | `POST /admin/events` | Write | — |
| [`createShowtime`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#createshowtime) | `POST /admin/events/{event_id}/showtimes` | Write | — |
| [`publishEvent`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#publishevent) | `POST /admin/events/{event_id}/publish` | Write | — |
| [`blockSeats`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#blockseats) | `POST /admin/showtimes/{showtime_id}/seats/block` | Write | — |
| [`unblockSeats`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#unblockseats) | `POST /admin/showtimes/{showtime_id}/seats/unblock` | Write | — |
| [`adminResendTicket`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#adminresendticket) | `POST /admin/tickets/{ticket_id}/resend` | Write | — |
| [`createVenue`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#createvenue) | `POST /admin/venues` | Write | — |
| [`updateVenue`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#updatevenue) | `PATCH /admin/venues/{venue_id}` | Write | — |
| [`updateEvent`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#updateevent) | `PATCH /admin/events/{event_id}` | Write | — |
| [`updateShowtime`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#updateshowtime) | `PATCH /admin/showtimes/{showtime_id}` | Write | — |
| [`putPriceTiers`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#putpricetiers) | `PUT /admin/events/{event_id}/price-tiers` | Write | — |
| [`addSkuPrice`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#addskuprice) | `POST /admin/events/{event_id}/price-tiers/{tier_id}/prices` | Write | — |
| [`putZonePrices`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#putzoneprices) | `PUT /admin/events/{event_id}/zone-prices` | Write | — |
| [`cancelEvent`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#cancelevent) | `POST /admin/events/{event_id}/cancel` | Write | — |
| [`cancelShowtime`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#cancelshowtime) | `POST /admin/showtimes/{showtime_id}/cancel` | Write | — |
| [`completeVenueImport`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#completevenueimport) | `POST /admin/venue-imports/{session_id}/complete` | Write | — |
| [`updateEventVisibility`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#updateeventvisibility) | `PUT /admin/events/{event_id}/visibility` | Write | — |
| [`updateZoneSales`](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/appendix/API_REFERENCE.md#updatezonesales) | `PATCH /admin/events/{event_id}/zones/sales` | Write | — |

Allowlist hiện có 53 operation. Các liên kết dẫn đến tham số, body, schema và HTTP status của từng API.
