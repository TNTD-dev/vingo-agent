# Đặc tả tool báo cáo cho Admin Copilot

**Trạng thái · Bản đề xuất để duyệt**  
**Phạm vi · 19 tính năng Dashboard, Thống kê và Biểu đồ đã chốt**

Tài liệu này đề xuất thay đổi cho backend, agent và frontend. Tên operation, endpoint và schema mới bên dưới là contract dự kiến. Các dòng hiện có ghi rõ phần nào được giữ và phần nào cần mở rộng.

- [Bảng Agent Tools, tab cần điền A–S](https://docs.google.com/spreadsheets/d/1ct2u1tYw_CGz4Is_f12cYQo4gGVlACcvSdb5A6UQ_c0/edit?gid=707526858#gid=707526858)
- [Bộ biểu đồ Figma](https://www.figma.com/design/wLd7IVrkjHUi4EkEJgUEYf/Vingo-Web-%E2%80%94-UI-UX?node-id=406-249)

## 1. Quyết định đề xuất

| Nhóm | Cách triển khai |
|---|---|
| Tool cũ cần sửa | `get_admin_dashboard`, `query_metric`, `list_metrics`. Giữ tên, cách gọi cũ và giá trị mặc định đã dùng. |
| Tool mới | `compare_metric_periods`, `get_inventory_report`, `get_checkin_report`, `get_order_report`, `get_payment_report`. |
| Tool cũ tiếp tục dùng | `list_admin_events` và `get_admin_event` để xác định sự kiện/suất. `admin_list_orders`, `admin_get_order` và `list_showtime_checkins` để tra chi tiết. `get_seatmap` để xem từng ghế. |
| Các đề xuất được gộp | `query_metric_series`, `query_metric_breakdown`, `query_metric_matrix` và `get_user_growth_report` dùng chung `query_metric`. Cách chia nhóm khác nhau, cùng nguồn chỉ số và quy tắc bộ lọc. |
| Chọn biểu đồ | Dữ liệu báo cáo đến từ tool. Bộ dựng block chọn biểu đồ theo ý định và kiểu dữ liệu. Chat và dashboard dùng chung component hiển thị. |

**Điểm xuất phát trong code.** Backend `queryMetric` đã có nhóm `none/hour/day/month/tier/zone`. Agent chỉ gửi `none`. Dashboard backend trả nhiều KPI, hai chuỗi bán vé và dữ liệu theo hạng, còn block chat hiện chỉ đưa tổng và chuỗi doanh thu vào `StatCards`. Frontend `StatCards` chỉ dùng số tổng. Vì vậy có thể triển khai KPI và biểu đồ toàn hệ thống từ dữ liệu hiện có trước. [Tool admin](../src/vingo_agent/tools/admin_read.py) · [Block báo cáo](../src/vingo_agent/tools/blocks.py) · [Backend reporting](../../../backend/vingo-backend/src/main/java/vingo/reporting/ReportingService.java) · [Bộ đọc block web](../../../frontend/vingo-web/src/blocks/adminPayloads.ts)

## 2. Đối chiếu đủ 19 tính năng

| # | Tính năng đã chốt | Mức đáp ứng hiện tại | Tool hoặc thay đổi cần thiết |
|---|---|---|---|
| 1 | Tra một chỉ số tổng | Có | `query_metric(group_by=none)`, giữ thẻ chỉ số và bộ lọc hiện tại. |
| 2 | Tra định nghĩa chỉ số | Có | `list_metrics`, bổ sung phạm vi, nhóm và chỉ dẫn tới tool chi tiết. |
| 3 | Tổng quan bán vé toàn hệ thống | Model đã có KPI chính | `get_admin_dashboard`, đưa nhiều KPI vào Report. |
| 4 | Tổng quan bán vé theo sự kiện/suất | Có từng giá trị tổng | Dùng `query_metric` với bộ lọc thống nhất. Bổ sung chuỗi có lọc. Gộp kết quả thành một Report tổng quan nếu đủ dữ liệu. |
| 5 | Tồn vé tại thời điểm tra | Có tỷ lệ và tra ghế từng khu | `get_inventory_report`. |
| 6 | Tình hình check-in và lịch sử quét | Có số check-in tổng và danh sách quét | `get_checkin_report` cho tỷ lệ và số chưa vào, giữ `list_showtime_checkins` cho chi tiết. |
| 7 | Thống kê đơn theo trạng thái | Có danh sách đơn | `get_order_report(group_by=status)`. |
| 8 | Thống kê giao dịch thanh toán | Có thông tin từng đơn | `get_payment_report`; đợt đầu thống kê VNPay theo trạng thái, ngày và mã lỗi. |
| 9 | Tăng trưởng người dùng mới | Có KPI hiện tại/kỳ trước | `query_metric(metric=new_users)` bổ sung chuỗi toàn hệ thống. |
| 10 | Biểu đồ doanh thu và vé bán toàn hệ thống | Model đã có chuỗi ngày/tháng | `get_admin_dashboard` hoặc `query_metric` mở rộng, dựng block cột/đường thật. |
| 11 | Biểu đồ bán vé theo sự kiện/suất | Có số tổng có lọc | `query_metric` mở nhóm thời gian trên cùng bộ lọc. |
| 12 | Xếp hạng khu/hạng vé | Backend có nhóm khu/hạng | `query_metric(group_by=zone/tier)`, nhãn nhóm và thứ tự giảm dần. |
| 13 | Tỷ trọng theo khu/hạng vé | Backend có giá trị theo nhóm | `query_metric(group_by=zone/tier)`, bổ sung tổng, tỷ trọng và nhóm còn lại. |
| 14 | So sánh giữa hai kỳ | Dashboard có kỳ trước liền kề; có thể truy vấn từng tổng | `compare_metric_periods` cho kỳ tùy chọn, cùng bộ lọc và số chênh lệch chuẩn. |
| 15 | Tiến độ bán vé/check-in kèm số gốc | Có tỷ lệ lấp đầy hoặc số đã vào | `get_inventory_report` và `get_checkin_report`. |
| 16 | Diễn biến trạng thái đơn theo ngày | Chưa có dữ liệu tổng hợp | `get_order_report(group_by=day_status)`. |
| 17 | Khung giờ cao điểm | Backend có mốc theo giờ lịch | `query_metric(group_by=hour/weekday_hour)`. |
| 18 | Vẽ tiếp, giữ chỉ số, kỳ và bộ lọc | Chưa có luồng báo cáo có cấu trúc | Dùng lại tool báo cáo theo phạm vi đã lưu và đổi cách nhóm khi người dùng yêu cầu. |
| 19 | Bảng số liệu từ biểu đồ | Có component bảng và một số dữ liệu chuỗi | Mở bảng từ cùng payload Report. |

## 3. Contract chung

### Phạm vi, thời gian và quyền

- Tool báo cáo chỉ đọc và chỉ dành cho Admin. Mọi ID filter đến từ đối tượng đã xác định trong hội thoại hoặc lựa chọn hợp lệ của UI. Giữ cơ chế `require_ref` và kiểm tra ở backend rằng suất thuộc sự kiện nếu truyền cả hai.
- Các kỳ giới hạn tối đa 366 ngày, dùng mốc ISO có múi giờ, tính theo `[from, to)`. Giờ Việt Nam là `Asia/Ho_Chi_Minh`. Tuần bắt đầu thứ Hai. Nhóm giờ lịch trong `query_metric` giới hạn 7 ngày mỗi truy vấn. Nếu khoảng thời gian không hợp lệ, hỏi lại hoặc yêu cầu đổi độ phân giải.
- `revenue` là tổng dòng vé của đơn PAID theo `paid_at`, vẫn dùng định nghĩa hiện có đối với vé VOID. `tickets_sold` đếm số lượng vé theo cùng mốc. `fill_rate` tính theo sức chứa và tồn bán của suất đủ điều kiện, lọc kỳ theo giờ bắt đầu suất. `checkins` là vé hợp lệ đã quét OK lần đầu, lọc theo thời điểm quét. `new_users` đếm tài khoản tạo mới theo `created_at` toàn hệ thống.
- Không suy ra tổng KPI, tồn bán hay mẫu số từ danh sách có phân trang. Với câu hỏi “toàn trận” và tool tồn/check-in chỉ nhận một suất, agent phải xác định suất hoặc nói rõ số liệu đang xét theo suất nào. Đợt đầu không gộp nhiều snapshot tồn/check-in thành một tỷ lệ chung ở model.

### Nhóm hợp lệ của query_metric

| Metric | Phạm vi | `group_by` đề xuất |
|---|---|---|
| `revenue`, `tickets_sold` | Toàn hệ thống, sự kiện hoặc suất | `none`, `hour`, `day`, `week`, `month`, `zone`, `tier`, `weekday_hour` |
| `fill_rate`, `checkins` | Toàn hệ thống, sự kiện hoặc suất | `none`. Dùng tool báo cáo chi tiết cho tử/mẫu và góc nhìn theo suất. |
| `new_users` | Toàn hệ thống | `none`, `day`, `week`, `month` |

Với `zone/tier`, gom bằng ID gốc, không gộp chỉ vì hai nhóm trùng tên. Khi nhiều sự kiện/sơ đồ có nhãn trùng nhau, nhãn hiển thị kèm sự kiện hoặc sơ đồ để phân biệt. Backend tính tổng trên toàn bộ nhóm trước khi áp dụng Top N. Mặc định `limit=12`, tối đa 20, kèm giá trị **Còn lại** nếu tổng đủ. Nếu chỉ có dữ liệu một phần, không vẽ biểu đồ vòng và không ghi phần trăm là tỷ trọng toàn tập.

`weekday_hour` cộng doanh thu hoặc vé bán theo **thứ địa phương × giờ trong ngày**, khác với chuỗi `hour` theo từng giờ lịch. Báo rõ đây là tổng theo kỳ đã chọn. Nếu kỳ chứa nhiều thứ Hai hơn thứ Ba thì tổng giữa các thứ có thể phản ánh cả số lần xuất hiện. Đợt này không tự chuyển sang bình quân theo giờ.

### Số 0, dữ liệu thiếu và giới hạn

- `coverage=complete|observed_only|partial`. `complete` xác nhận phủ đủ phạm vi yêu cầu, `observed_only` trả các mốc/nhóm quan sát được, `partial` cho biết có phần thiếu hoặc bị giới hạn.
- Dùng số 0 khi nguồn xác nhận. Với ô hoặc ngày chưa biết, dùng `null` hoặc bỏ điểm và ghi chú; không tự nối đường qua khoảng trống. Biểu đồ hiện trạng thái rỗng khi không có điểm dùng được.
- `fill_rate` hiện có thể trả 0 khi mẫu số bằng 0. Giữ hành vi cũ trong số liệu legacy; khi mở rộng tử/mẫu và khi dựng Report, ghi rõ **Chưa có sức chứa** nếu mẫu số bằng 0. Tỷ lệ mới của tồn vé, đơn, thanh toán và check-in trả `null` khi mẫu số bằng 0.
- Kỳ đối chiếu bằng 0 giữ chênh lệch tuyệt đối của số cộng được, để `percent_change=null`. Chênh lệch giữa hai tỷ lệ dùng điểm phần trăm và chỉ tính khi cả hai tỷ lệ xác định được.
- Giữ envelope tool hiện tại `{ok,data,meta}` hoặc `{ok,error,meta}`. Cột H bên dưới mô tả các field trong `data`. Projection lọc theo allowlist, kiểm tra số hữu hạn và bộ lọc backend thực thi. Giữ giới hạn kích thước của agent. Nếu series/ma trận vượt ngân sách, giảm chi tiết theo độ phân giải do người dùng chấp nhận hoặc trả trạng thái partial có phạm vi rõ ràng. Bảng và biểu đồ dùng cùng tập điểm được công bố.
- Dữ liệu đưa vào model chỉ gồm số tổng hợp và định danh nghiệp vụ cần hiển thị. Gỡ email, số điện thoại, QR, URL thanh toán, raw gateway và mã giao dịch cá nhân khỏi projection báo cáo.

## 4. Các dòng Agent Tools để duyệt

Các mục phía dưới dùng đúng thứ tự 19 cột của tab **Agent Tools**. Hai cột N/O để `—` vì tool đọc không tạo đề xuất. Kiểm tra đầu vào nằm ở G, Q và trong schema. STT của các tool cũ giữ nguyên theo sheet; mã Mới 01–05 là thứ tự trong bản duyệt và sẽ được đổi thành STT nối tiếp khi ghi bảng. JSON Schema dưới mỗi dòng là nội dung cột S. Các ràng buộc giữa các trường như quan hệ suất–sự kiện, độ dài kỳ và tổ hợp metric–group được validate tại runtime.

### `get_admin_dashboard`

| Cột | Giá trị dự kiến |
|---|---|
| A · # | Cũ · giữ STT của dòng hiện tại |
| B · Vai trò | Admin |
| C · Loại | Đọc |
| D · Tool | `get_admin_dashboard` |
| E · Chức năng | Trả tổng quan bán vé toàn hệ thống và dữ liệu có thể hiển thị thành cụm KPI, chuỗi thời gian hoặc cơ cấu vé theo hạng. |
| F · Khi nào gọi / ví dụ | “Tổng quan bán vé tháng này.” hoặc “Cho tôi biểu đồ vé bán toàn hệ thống theo tháng.” |
| G · Tham số (input) | `time_from, time_to, group_by=day\|month (mặc định day).` |
| H · Kết quả trả về cho model (output) | `from, to, timezone, computed_at, current{revenue,tickets_sold,new_users?}, previous{revenue,tickets_sold,new_users?}, previous_period{from,to}, on_sale_showtimes, revenue{unit,series}, tickets{unit,series}, tiers{unit,items[],total,coverage}?. Mỗi điểm series có key, label, value; mỗi nhóm tiers có id?, label, value, share_pct?.` |
| I · Block UI | Report → cụm KPI, cột/đường cho chuỗi; thanh ngang/vòng cho tiers theo ý người dùng. |
| J · API (operationId) | `getAdminDashboard` |
| K · Method | `GET` |
| L · Endpoint backend | `/api/v1/admin/dashboard` |
| M · Module backend | reporting |
| N · Kiểm tra trước khi đề xuất | — |
| O · Hạn đề xuất | — |
| P · Trạng thái | Hiện có · đề xuất mở rộng |
| Q · Ghi chú | Giữ nguyên input. Mở projection để đưa tiers, hai chuỗi và các KPI vào Report. Kỳ trước liền kề, cùng độ dài; trả previous_period tường minh qua contract nếu API chưa có. Chỉ đưa tiers vào Report với nhãn đã kiểm và tổng đã đối chiếu. on_sale_showtimes là số tại thời điểm tra. Tool chỉ dùng cho toàn hệ thống. |
| R · Description (docstring nguyên văn — model nhận) | Lấy báo cáo bán vé toàn hệ thống trong [time_from, time_to) theo giờ Việt Nam. Trả KPI hiện tại và kỳ liền trước cùng độ dài, chuỗi doanh thu và vé bán theo ngày hoặc tháng, và cơ cấu vé theo hạng khi có dữ liệu. Số suất đang mở bán tính tại thời điểm tra. Dùng query_metric khi cần lọc sự kiện hoặc suất. → getAdminDashboard |
| S · JSON schema input (model nhận) | Schema ngay dưới bảng. |

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "time_from": {
      "type": "string",
      "format": "date-time"
    },
    "time_to": {
      "type": "string",
      "format": "date-time"
    },
    "group_by": {
      "type": "string",
      "enum": [
        "day",
        "month"
      ],
      "default": "day"
    }
  },
  "required": [
    "time_from",
    "time_to"
  ]
}
```

### `query_metric`

| Cột | Giá trị dự kiến |
|---|---|
| A · # | Cũ · giữ STT của dòng hiện tại |
| B · Vai trò | Admin |
| C · Loại | Đọc |
| D · Tool | `query_metric` |
| E · Chức năng | Tra một chỉ số tổng, chuỗi thời gian, phân nhóm hoặc giờ cao điểm trên cùng contract. |
| F · Khi nào gọi / ví dụ | “Doanh thu trận này?”, “Vẽ doanh thu theo ngày”, “Khu nào bán nhiều nhất?”, “VIP chiếm bao nhiêu phần trăm doanh thu?” |
| G · Tham số (input) | `metric, time_from, time_to, event_id?, showtime_id?, group_by=none\|hour\|day\|week\|month\|zone\|tier\|weekday_hour (mặc định none), limit? (1–20, chỉ zone/tier).` |
| H · Kết quả trả về cho model (output) | `metric, unit, from, to, timezone, computed_at, filters, definition, time_basis, coverage. group_by=none → value và numerator?/denominator? nếu nguồn hỗ trợ. Nhóm thời gian → series[{key,label,start,end,value}]. zone/tier → items[{id?,label,value,share_pct?}], total?, other_value?, group_count. weekday_hour → rows[], columns[], cells[{weekday,hour,value}].` |
| I · Block UI | Report → thẻ tổng; cột/đường theo thời gian; thanh ngang/vòng theo nhóm; bản đồ nhiệt cho weekday_hour; bảng chi tiết. |
| J · API (operationId) | `queryMetric` |
| K · Method | `GET` |
| L · Endpoint backend | `/api/v1/admin/reports/metrics` |
| M · Module backend | reporting |
| N · Kiểm tra trước khi đề xuất | — |
| O · Hạn đề xuất | — |
| P · Trạng thái | Hiện có · đề xuất mở rộng |
| Q · Ghi chú | Mặc định none giữ tương thích với caller cũ. Backend đã có hour/day/month/tier/zone; agent hiện ép none. Backend cần bổ sung week, weekday_hour, new_users, nhãn nhóm và metadata Top N. Agent kiểm tra UUID theo resource ref và backend xác thực quan hệ event/showtime. Không đổi phạm vi ngầm khi tổ hợp không hợp lệ. |
| R · Description (docstring nguyên văn — model nhận) | Tra một chỉ số trong [time_from, time_to) theo giờ Việt Nam. Dùng none để lấy số tổng, hour/day/week/month để lấy chuỗi, zone/tier để chia nhóm, weekday_hour để xem giờ cao điểm. revenue và tickets_sold hỗ trợ mọi nhóm trên. new_users chỉ hỗ trợ none/day/week/month và phạm vi toàn hệ thống. fill_rate và checkins dùng none; báo cáo chi tiết dùng get_inventory_report hoặc get_checkin_report. Giữ bộ lọc của lượt báo cáo trước khi người dùng yêu cầu vẽ hoặc đổi cách nhóm. → queryMetric |
| S · JSON schema input (model nhận) | Schema ngay dưới bảng. |

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "time_from": {
      "type": "string",
      "format": "date-time"
    },
    "time_to": {
      "type": "string",
      "format": "date-time"
    },
    "metric": {
      "type": "string",
      "enum": [
        "revenue",
        "tickets_sold",
        "fill_rate",
        "checkins",
        "new_users"
      ]
    },
    "event_id": {
      "anyOf": [
        {
          "type": "string",
          "format": "uuid"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "showtime_id": {
      "anyOf": [
        {
          "type": "string",
          "format": "uuid"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "group_by": {
      "type": "string",
      "enum": [
        "none",
        "hour",
        "day",
        "week",
        "month",
        "zone",
        "tier",
        "weekday_hour"
      ],
      "default": "none"
    },
    "limit": {
      "anyOf": [
        {
          "type": "integer",
          "minimum": 1,
          "maximum": 20
        },
        {
          "type": "null"
        }
      ],
      "default": null
    }
  },
  "required": [
    "time_from",
    "time_to",
    "metric"
  ]
}
```

### `list_metrics`

| Cột | Giá trị dự kiến |
|---|---|
| A · # | Cũ · giữ STT của dòng hiện tại |
| B · Vai trò | Admin |
| C · Loại | Đọc |
| D · Tool | `list_metrics` |
| E · Chức năng | Liệt kê chỉ số, cách tính và tổ hợp phạm vi/phân nhóm mà agent có thể thực hiện. |
| F · Khi nào gọi / ví dụ | “Copilot thống kê được những gì?”, “Tỷ lệ lấp đầy tính ra sao?” |
| G · Tham số (input) | `time_from, time_to (giữ tham số hiện tại).` |
| H · Kết quả trả về cho model (output) | `from,to,timezone,computed_at,computed_at_basis,interval,metrics[{metric,label,unit,definition,time_basis,supported_scopes,supported_groups,detail_tool?}].` |
| I · Block UI | — (trả văn bản trong chat). |
| J · API (operationId) | `— (local)` |
| K · Method | `—` |
| L · Endpoint backend | `—` |
| M · Module backend | — (agent/reporting) |
| N · Kiểm tra trước khi đề xuất | — |
| O · Hạn đề xuất | — |
| P · Trạng thái | Hiện có · đề xuất mở rộng |
| Q · Ghi chú | Đọc cùng danh mục khả năng dùng để validate tool. Chỉ công bố chỉ số, nhóm và bộ lọc đã phát hành. computed_at là lúc dựng danh mục. |
| R · Description (docstring nguyên văn — model nhận) | Liệt kê chỉ số báo cáo đang được hỗ trợ, cách tính, đơn vị, mốc thời gian, phạm vi và cách phân nhóm. computed_at là lúc dựng danh mục. Dùng query_metric khi người dùng cần giá trị thực tế. → list_metrics (local) |
| S · JSON schema input (model nhận) | Schema ngay dưới bảng. |

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "time_from": {
      "type": "string",
      "format": "date-time"
    },
    "time_to": {
      "type": "string",
      "format": "date-time"
    }
  },
  "required": [
    "time_from",
    "time_to"
  ]
}
```

### `compare_metric_periods`

| Cột | Giá trị dự kiến |
|---|---|
| A · # | Mới 01 · STT chính thức theo tab khi thêm |
| B · Vai trò | Admin |
| C · Loại | Đọc |
| D · Tool | `compare_metric_periods` |
| E · Chức năng | So sánh cùng một chỉ số và phạm vi giữa hai kỳ trên cùng snapshot backend. |
| F · Khi nào gọi / ví dụ | “So doanh thu trận này với kỳ trước”, “So tháng 11 với tháng 10”, “Tỷ lệ lấp đầy tăng mấy điểm phần trăm?” |
| G · Tham số (input) | `metric, time_from, time_to, comparison_from?, comparison_to?, event_id?, showtime_id?. Bỏ cả hai mốc đối chiếu để dùng kỳ liền kề cùng độ dài; nếu nhập thì nhập đủ cặp.` |
| H · Kết quả trả về cho model (output) | `metric,unit,timezone,computed_at,filters,time_basis,current{from,to,value},comparison{from,to,value},delta{absolute,percent_change,percentage_points},comparison_mode,coverage,warnings[].` |
| I · Block UI | Report → hai thanh so sánh, giá trị hai kỳ và chênh lệch; tỷ lệ dùng điểm phần trăm. |
| J · API (operationId) | `compareMetricPeriods` |
| K · Method | `GET` |
| L · Endpoint backend | `/api/v1/admin/reports/metric-comparison` |
| M · Module backend | reporting |
| N · Kiểm tra trước khi đề xuất | — |
| O · Hạn đề xuất | — |
| P · Trạng thái | Đề xuất · chờ duyệt |
| Q · Ghi chú | API mới. Hai kỳ dùng chung định nghĩa, snapshot và bộ lọc. Từ kỳ gốc 0, percent_change=null. Với unit=percent, absolute và percent_change để null, trả percentage_points. Nếu hai kỳ khác độ dài, phản hồi ghi rõ; không tự chuẩn hóa theo ngày. new_users chỉ toàn hệ thống. |
| R · Description (docstring nguyên văn — model nhận) | So sánh một chỉ số giữa kỳ chính và kỳ đối chiếu, cùng phạm vi và cách tính. Nếu thiếu cả hai mốc đối chiếu, dùng kỳ liền trước cùng độ dài. Nếu người dùng chọn hai kỳ cụ thể, truyền đủ mốc của cả hai. Với tỷ lệ, dùng điểm phần trăm. Không chia cho kỳ gốc bằng 0. → compareMetricPeriods |
| S · JSON schema input (model nhận) | Schema ngay dưới bảng. |

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "time_from": {
      "type": "string",
      "format": "date-time"
    },
    "time_to": {
      "type": "string",
      "format": "date-time"
    },
    "metric": {
      "type": "string",
      "enum": [
        "revenue",
        "tickets_sold",
        "fill_rate",
        "checkins",
        "new_users"
      ]
    },
    "event_id": {
      "anyOf": [
        {
          "type": "string",
          "format": "uuid"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "showtime_id": {
      "anyOf": [
        {
          "type": "string",
          "format": "uuid"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "comparison_from": {
      "anyOf": [
        {
          "type": "string",
          "format": "date-time"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "comparison_to": {
      "anyOf": [
        {
          "type": "string",
          "format": "date-time"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    }
  },
  "required": [
    "time_from",
    "time_to",
    "metric"
  ],
  "oneOf": [
    {
      "properties": {
        "comparison_from": {
          "type": "null"
        },
        "comparison_to": {
          "type": "null"
        }
      }
    },
    {
      "required": [
        "comparison_from",
        "comparison_to"
      ],
      "properties": {
        "comparison_from": {
          "type": "string",
          "format": "date-time"
        },
        "comparison_to": {
          "type": "string",
          "format": "date-time"
        }
      }
    }
  ]
}
```

### `get_inventory_report`

| Cột | Giá trị dự kiến |
|---|---|
| A · # | Mới 02 · STT chính thức theo tab khi thêm |
| B · Vai trò | Admin |
| C · Loại | Đọc |
| D · Tool | `get_inventory_report` |
| E · Chức năng | Tổng hợp tồn vé hiện tại của một suất, gồm khu ngồi và khu đứng. |
| F · Khi nào gọi / ví dụ | “Suất 19:00 còn bao nhiêu vé mua được?”, “Khu nào đã bán hết?”, “Suất này lấp đầy bao nhiêu phần trăm?” |
| G · Tham số (input) | `showtime_id bắt buộc; group_by=none\|zone\|tier (mặc định none).` |
| H · Kết quả trả về cho model (output) | `showtime_id,event_id,showtime_label,sale_status,as_of,coverage,totals{capacity,sold,held,blocked,available_inventory,purchasable,sold_rate_pct},items?[{id?,label,capacity,sold,held,blocked,available_inventory,purchasable,sold_rate_pct}],warnings[].` |
| I · Block UI | Report → tiến độ đã bán, số mua được; thanh ngang hoặc bảng nếu chia khu/hạng. |
| J · API (operationId) | `getAdminInventoryReport` |
| K · Method | `GET` |
| L · Endpoint backend | `/api/v1/admin/reports/inventory` |
| M · Module backend | reporting |
| N · Kiểm tra trước khi đề xuất | — |
| O · Hạn đề xuất | — |
| P · Trạng thái | Đề xuất · chờ duyệt |
| Q · Ghi chú | API mới. Snapshot hiện tại, không nhận kỳ lịch sử. capacity chỉ tính khu bật bán và có hạng. available_inventory dùng quy tắc tồn khả dụng của luồng tìm/mua vé; purchasable còn xét trạng thái công bố/hiển thị và giờ bán. held/blocked theo khả năng của nguồn; bản ghi thiếu phải báo partial, không gán nhầm bằng 0. Không trả danh sách ghế. |
| R · Description (docstring nguyên văn — model nhận) | Xem tồn vé hiện tại của suất đã xác định, tổng hoặc theo khu/hạng. Trả sức chứa mở bán, đã bán, đang giữ, bị khóa, tồn khả dụng và số còn có thể mua theo trạng thái mở bán. Dùng số mua được khi người dùng hỏi còn mua bao nhiêu vé. Không dùng để trả lời tồn vé của một thời điểm trong quá khứ. → getAdminInventoryReport |
| S · JSON schema input (model nhận) | Schema ngay dưới bảng. |

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "showtime_id": {
      "type": "string",
      "format": "uuid"
    },
    "group_by": {
      "type": "string",
      "enum": [
        "none",
        "zone",
        "tier"
      ],
      "default": "none"
    }
  },
  "required": [
    "showtime_id"
  ]
}
```

### `get_checkin_report`

| Cột | Giá trị dự kiến |
|---|---|
| A · # | Mới 03 · STT chính thức theo tab khi thêm |
| B · Vai trò | Admin |
| C · Loại | Đọc |
| D · Tool | `get_checkin_report` |
| E · Chức năng | Tổng hợp số vé hợp lệ, đã vào, chưa vào và chuỗi check-in của một suất. |
| F · Khi nào gọi / ví dụ | “Suất này còn bao nhiêu khách chưa vào?”, “Lượt check-in theo giờ thế nào?” |
| G · Tham số (input) | `showtime_id bắt buộc; group_by=none\|zone\|hour (mặc định none).` |
| H · Kết quả trả về cho model (output) | `showtime_id,event_id,showtime_label,as_of,coverage,totals{eligible_tickets,checked_in_tickets,not_checked_in_tickets,checkin_rate_pct},items?[{zone_id?,label,eligible_tickets,checked_in_tickets,not_checked_in_tickets,checkin_rate_pct}],series?[{start,end,label,value}],rejections[{reason,count}],warnings[].` |
| I · Block UI | Report → thẻ hoặc tiến độ cho cả suất, thanh ngang theo khu, cột lượt check-in theo giờ; lịch sử quét chi tiết từ list_showtime_checkins. |
| J · API (operationId) | `getAdminCheckinReport` |
| K · Method | `GET` |
| L · Endpoint backend | `/api/v1/admin/reports/checkins` |
| M · Module backend | reporting |
| N · Kiểm tra trước khi đề xuất | — |
| O · Hạn đề xuất | — |
| P · Trạng thái | Đề xuất · chờ duyệt |
| Q · Ghi chú | API mới. Đợt đầu tra một suất. Vé hợp lệ là vé ISSUED/USED của đơn PAID thuộc suất, loại VOID. Check-in tính vé hợp lệ có lần quét OK đầu tiên của đúng suất. Tỷ lệ chia theo tập vé hợp lệ cùng nhóm, không chia theo số lượt quét. Theo giờ chỉ biểu diễn số vé check-in lần đầu trong mỗi giờ. Quét bị từ chối đếm lượt riêng. |
| R · Description (docstring nguyên văn — model nhận) | Tổng hợp check-in cho một suất đã xác định. Trả số vé hợp lệ, số vé duy nhất đã vào, số chưa vào và tỷ lệ; có thể chia theo khu hoặc trả lượt check-in lần đầu theo giờ. Lượt quét bị từ chối là số lần quét riêng. Dùng list_showtime_checkins để tra lịch sử từng lượt. → getAdminCheckinReport |
| S · JSON schema input (model nhận) | Schema ngay dưới bảng. |

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "showtime_id": {
      "type": "string",
      "format": "uuid"
    },
    "group_by": {
      "type": "string",
      "enum": [
        "none",
        "zone",
        "hour"
      ],
      "default": "none"
    }
  },
  "required": [
    "showtime_id"
  ]
}
```

### `get_order_report`

| Cột | Giá trị dự kiến |
|---|---|
| A · # | Mới 04 · STT chính thức theo tab khi thêm |
| B · Vai trò | Admin |
| C · Loại | Đọc |
| D · Tool | `get_order_report` |
| E · Chức năng | Đếm đơn theo trạng thái hiện tại của tập đơn được tạo trong kỳ, trả cả chuỗi ngày khi cần. |
| F · Khi nào gọi / ví dụ | “Tháng này bao nhiêu đơn hết hạn?”, “Vẽ số đơn theo trạng thái từng ngày.” |
| G · Tham số (input) | `time_from, time_to, event_id?, showtime_id?, group_by=status\|day_status (mặc định status).` |
| H · Kết quả trả về cho model (output) | `from,to,timezone,computed_at,filters,time_basis,coverage,total_orders,by_status[{status,count}],paid_share_pct,by_day?[{start,end,label,total_orders,by_status[]}].` |
| I · Block UI | Report → thẻ tổng, thanh ngang theo trạng thái, cột chồng theo ngày hoặc bảng. |
| J · API (operationId) | `getAdminOrderReport` |
| K · Method | `GET` |
| L · Endpoint backend | `/api/v1/admin/reports/orders` |
| M · Module backend | reporting |
| N · Kiểm tra trước khi đề xuất | — |
| O · Hạn đề xuất | — |
| P · Trạng thái | Đề xuất · chờ duyệt |
| Q · Ghi chú | API mới. Kỳ lọc theo ticket_order.created_at; trạng thái đọc tại computed_at. Mỗi đơn đếm một lần. Chuỗi ngày nói về đơn tạo trong ngày và trạng thái hiện tại của chúng. Tra từng đơn bằng admin_list_orders/admin_get_order. NEEDS_REVIEW vẫn thao tác trong Portal. |
| R · Description (docstring nguyên văn — model nhận) | Thống kê đơn được tạo trong [time_from, time_to) theo giờ Việt Nam, tùy chọn lọc sự kiện hoặc suất. Đếm mỗi đơn một lần theo trạng thái hiện tại và có thể chia theo ngày tạo đơn. Dùng admin_list_orders để xem từng đơn. → getAdminOrderReport |
| S · JSON schema input (model nhận) | Schema ngay dưới bảng. |

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "time_from": {
      "type": "string",
      "format": "date-time"
    },
    "time_to": {
      "type": "string",
      "format": "date-time"
    },
    "event_id": {
      "anyOf": [
        {
          "type": "string",
          "format": "uuid"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "showtime_id": {
      "anyOf": [
        {
          "type": "string",
          "format": "uuid"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "group_by": {
      "type": "string",
      "enum": [
        "status",
        "day_status"
      ],
      "default": "status"
    }
  },
  "required": [
    "time_from",
    "time_to"
  ]
}
```

### `get_payment_report`

| Cột | Giá trị dự kiến |
|---|---|
| A · # | Mới 05 · STT chính thức theo tab khi thêm |
| B · Vai trò | Admin |
| C · Loại | Đọc |
| D · Tool | `get_payment_report` |
| E · Chức năng | Thống kê lần thử thanh toán theo trạng thái, theo ngày tạo lần thử hoặc mã phản hồi của lần thất bại. |
| F · Khi nào gọi / ví dụ | “Tuần này có bao nhiêu lần thanh toán lỗi?”, “Vẽ tỷ lệ thành công theo ngày”, “Lỗi VNPay nào gặp nhiều nhất?” |
| G · Tham số (input) | `time_from, time_to, event_id?, showtime_id?, group_by=status\|day_status\|failure_code (mặc định status).` |
| H · Kết quả trả về cho model (output) | `from,to,timezone,computed_at,filters,time_basis,coverage,provider,total_attempts,by_status[{status,count}],success_rate_pct,success_rate_numerator,success_rate_denominator,by_day?[{start,end,label,by_status[],success_rate_pct}],failures?[{code,label,count}],successful_amount_vnd?,warnings[].` |
| I · Block UI | Report → thẻ tỷ lệ, thanh ngang trạng thái/mã lỗi, cột chồng theo ngày hoặc bảng. |
| J · API (operationId) | `getAdminPaymentReport` |
| K · Method | `GET` |
| L · Endpoint backend | `/api/v1/admin/reports/payments` |
| M · Module backend | reporting |
| N · Kiểm tra trước khi đề xuất | — |
| O · Hạn đề xuất | — |
| P · Trạng thái | Đề xuất · chờ duyệt |
| Q · Ghi chú | API mới. Đếm theo payment.id và payment.created_at; mỗi đơn có thể có nhiều lần thử. Tỷ lệ = SUCCEEDED / (SUCCEEDED + FAILED + EXPIRED); OPEN hiển thị riêng. Với mã lỗi, lấy mã an toàn mới nhất của lần thử hiện FAILED; mỗi payment.id đếm một lần; mã thiếu đưa nhóm Không rõ. Schema hiện có VNPay, chưa xác nhận chiều phương thức. Chỉ trả successful_amount_vnd khi có nguồn số tiền đã xác nhận theo lần thử; không suy ra từ tổng đơn. Không trả gateway raw, mã giao dịch cá nhân, URL hoặc PII. |
| R · Description (docstring nguyên văn — model nhận) | Thống kê lần thử thanh toán trong [time_from, time_to) theo ngày tạo lần thử. Đếm mỗi payment một lần, kể cả khi một đơn có nhiều lần thử. Trả trạng thái, tỷ lệ thành công trên lần thử đã kết thúc và nhóm mã lỗi an toàn. Nếu người dùng hỏi theo phương thức, giải thích phạm vi nguồn hiện hỗ trợ VNPay. → getAdminPaymentReport |
| S · JSON schema input (model nhận) | Schema ngay dưới bảng. |

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "time_from": {
      "type": "string",
      "format": "date-time"
    },
    "time_to": {
      "type": "string",
      "format": "date-time"
    },
    "event_id": {
      "anyOf": [
        {
          "type": "string",
          "format": "uuid"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "showtime_id": {
      "anyOf": [
        {
          "type": "string",
          "format": "uuid"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "group_by": {
      "type": "string",
      "enum": [
        "status",
        "day_status",
        "failure_code"
      ],
      "default": "status"
    }
  },
  "required": [
    "time_from",
    "time_to"
  ]
}
```

## 5. Contract cho block Report và cách chọn biểu đồ

Đề xuất thêm `type=Report` vào hợp đồng chat, giữ renderer cũ cho `StatCards` và `Chart` để đọc lại hội thoại đã lưu. Agent dựng Report từ dữ liệu qua projection; model viết phần thuyết minh và không trả mã Mermaid để vẽ biểu đồ. Quy tắc dưới đây áp dụng cho dữ liệu đã kiểm, độc lập với tên tool.

```ts
type ReportPayload = {
  title: string
  metric: string
  unit: string
  period?: { from: string; to: string; timezone: string }
  as_of: string
  scope: { event_id?: string; showtime_id?: string; label?: string }
  status: 'ok' | 'empty' | 'partial'
  coverage: 'complete' | 'observed_only' | 'partial'
  warnings?: string[]
  content:
    | { view: 'kpi'; values: { label: string; value: number | null; unit: string }[] }
    | { view: 'column' | 'line'; points: { key: string; label: string; value: number | null }[] }
    | { view: 'bar' | 'donut'; items: { key: string; label: string; value: number; share_pct?: number }[] }
    | { view: 'comparison'; items: { label: string; value: number | null }[]; delta: { absolute?: number | null; percent_change?: number | null; percentage_points?: number | null } }
    | { view: 'progress'; value: number | null; numerator: number; denominator: number; details?: { label: string; value: number | null }[] }
    | { view: 'stacked_column'; categories: { key: string; label: string }[]; series: { key: string; label: string; values: (number | null)[] }[] }
    | { view: 'heatmap'; rows: string[]; columns: string[]; cells: { row: string; column: string; value: number | null }[] }
    | { view: 'table'; columns: { key: string; label: string; unit?: string }[]; rows: Record<string, string | number | null>[] }
}
```

| Ý định đã xác định | Dữ liệu | View mặc định |
|---|---|---|
| Tổng bao nhiêu, tổng quan | Một hoặc nhiều KPI | `kpi` |
| Vẽ theo thời gian | Kỳ liên tục có ít nhất 8 điểm hợp lệ | `line` |
| Vẽ theo thời gian | Ít điểm, các điểm rời rạc hoặc hỏi giá trị từng mốc | `column` |
| Xếp hạng nhóm | Giá trị cùng đơn vị, sắp theo số giảm dần | `bar` |
| Xem tỷ trọng | 2–5 nhóm, giá trị cộng được, cùng tổng đã xác nhận và tổng lớn hơn 0 | `donut`. Dùng `bar` cho nhiều nhóm, nhóm có tỷ lệ riêng hoặc thiếu tổng. |
| So sánh hai kỳ | Hai giá trị cùng chỉ số và phạm vi | `comparison` |
| Xem tiến độ | Một tỷ lệ với tử số và mẫu số hợp lệ | `progress`. Chỉ có phần trăm thì dùng `kpi`. |
| Diễn biến theo trạng thái | Mỗi đơn thuộc một trạng thái, các nhóm cộng được | `stacked_column` |
| Giờ cao điểm theo thứ | Hai chiều thứ và giờ | `heatmap` |
| Xem chi tiết hoặc biểu đồ lỗi | Dữ liệu số còn đọc được | `table`. Bảng lấy từ cùng payload. |

Agent dùng ý định có cấu trúc gồm chỉ số, phạm vi, kỳ, chiều nhóm và mục đích hiển thị. Block builder kiểm điều kiện dữ liệu rồi mới chọn view. Khi người dùng yêu cầu một loại biểu đồ cụ thể và dữ liệu phù hợp, giữ lựa chọn của họ. Nếu biểu đồ không biểu diễn đúng tập dữ liệu, dùng dạng phù hợp và giải thích ngắn. Trong một lượt, tránh phát thẻ tổng lặp lại khi người dùng chỉ yêu cầu thêm biểu đồ.

**Luồng follow-up.** Giữ tham chiếu báo cáo gần nhất đã hoàn thành của chính cuộc chat. Lưu chỉ số, kỳ, bộ lọc đã xác thực và chiều nhóm, không dựa vào văn bản do model tự nhớ để dựng lại ID. “Vẽ biểu đồ” sau báo cáo tổng sẽ lấy chuỗi cùng kỳ; “chia theo khu” đổi sang nhóm khu; “so với tháng trước” giữ chỉ số và lọc, đổi kỳ đối chiếu. Với nhắc lại nguồn đã lưu, kiểm tra scope và quyền lại nếu cần truy vấn. Nếu câu trước có nhiều chỉ số mà yêu cầu mới chưa chỉ rõ, hỏi đúng một ý còn thiếu.

## 6. Các quyết định cần chốt trước khi code

- [ ] **Danh sách tool.** Duyệt 3 tool mở rộng và 5 tool mới, gồm tên, input, output và luồng gọi ở mục 4.
- [ ] **Kỳ và mốc dữ liệu.** Đơn dùng ngày tạo và trạng thái hiện tại. Thanh toán dùng ngày tạo lần thử và tỷ lệ trên lần thử đã kết thúc. Tồn và check-in chi tiết ưu tiên một suất tại thời điểm tra.
- [ ] **Thanh toán theo phương thức.** Đợt đầu dùng chiều trạng thái, mã lỗi và thời gian trên nguồn VNPay hiện có. Nếu cần so sánh thẻ, QR hoặc nhiều phương thức, phải xác định trường phương thức chuẩn hóa và khả năng phủ dữ liệu cũ trước.
- [ ] **Biểu đồ.** Duyệt ngưỡng chuỗi liên tục, quy tắc tỷ trọng, Top N, mẫu số 0 và bản đồ nhiệt. Bảng chi tiết dùng cùng payload.
- [ ] **Tương thích.** Duyệt thêm Report và giữ cách đọc block cũ. Chốt cập nhật hợp đồng stream/REST và client sinh từ OpenAPI trước khi bật block mới.

## 7. Trình tự triển khai sau khi duyệt

| Đợt | Kết quả cần hoàn thành | Kiểm tra nghiệm thu |
|---|---|---|
| 1 · Dữ liệu có sẵn | Cụm KPI dashboard, biểu đồ doanh thu/vé theo ngày hoặc tháng, bảng chi tiết và đọc lại block cũ. | Mẫu 4 ngày trong tháng 11 cộng đúng 66.250.000 ₫. Chat hiển thị 4 cột và bảng cùng 4 dòng. Không điền 0 cho ngày chưa xác nhận. |
| 2 · Lọc, cơ cấu, so sánh và tồn | Mở rộng query/list, thêm so sánh và tồn vé. Hoàn thiện sáu mẫu Figma và follow-up đổi cách nhóm. | Giữ đúng sự kiện/suất khi vẽ tiếp. Hai hạng trùng tên vẫn tách đúng ID. Top N giữ tổng đúng. Suất hết giờ bán vẫn phân biệt tồn và số có thể mua. Kỳ gốc 0 và mẫu số 0 hiển thị đúng. |
| 3 · Vận hành và phân tích nâng cao | Check-in, đơn, thanh toán, người dùng mới và giờ cao điểm. | Quét lặp không tăng số người đã vào. Một đơn nhiều lần thử được đếm đúng ở hai báo cáo. Không tuyên bố khả năng phân loại theo phương thức khi nguồn thiếu. Kiểm tra mốc giờ Việt Nam và các ô ma trận thiếu dữ liệu. |

Mỗi đợt cập nhật tài liệu thiết kế canonical, API contract nếu có đổi, registry, projection, block và eval tương ứng. Phần thống kê thanh toán chỉ đọc số liệu tổng hợp. Cập nhật cột Trạng thái của bảng sau khi chức năng qua kiểm tra end-to-end.

