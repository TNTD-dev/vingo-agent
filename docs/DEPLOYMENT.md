# Agent Deployment

## Infrastructure Requirements

Python 3.12 và uv để chạy local. Runtime image dùng Uvicorn cổng `8090` trên mạng Compose riêng. PostgreSQL 18 lưu schema `agent`, với role có quyền tạo/sửa đối tượng trong schema khi chạy Alembic. Cần kết nối outbound tới Backend và model provider.

## Environment Configuration

| Configuration | Usage |
| --- | --- |
| `DATABASE_URL` | URL `postgresql+asyncpg://…`, ưu tiên role sở hữu riêng schema `agent`. |
| `BACKEND_URL` | Base URL Backend gồm `/api/v1`, ví dụ `http://api:8080/api/v1` trên mạng Compose. |
| `AGENT_TOKEN_SECRET` | Bí mật chung với Backend để kiểm HS256. Cần ít nhất 32 byte UTF-8. Cả hai tiến trình dùng nguyên giá trị cấu hình. |
| `AGENT_MODEL`, `AGENT_FALLBACK_MODEL` | Model chính và model fallback. Đặt fallback rỗng để tắt nếu không có provider tương ứng. |
| `OPENAI_API_KEY`, `DEEPSEEK_API_KEY` | Ví dụ key được provider SDK đọc từ process env. Quyền sử dụng model thật cần xác minh trên môi trường đích. |
| `TURN_DEADLINE_S`, `MAX_MODEL_CALLS`, `MAX_TOOL_CALLS`, `MAX_INPUT_CHARS`, `LEASE_S` | Giới hạn và lease. Mặc định lần lượt 120, 20, 40, 4.000 và 150. Khi đổi deadline, giữ lease đủ dài để bao trọn turn. |
| `COMPACT_RATIO`, `CONTEXT_WINDOW_TOKENS`, `OUTPUT_RESERVED_TOKENS`, `DEFAULT_CHARS_PER_TOKEN` | Ngưỡng và ước lượng ngân sách context. |
| `AGENT_DISABLED_TOOLS` | Danh sách tool tắt, phân tách bằng dấu phẩy. |
| `LOG_LEVEL`, `OTEL_EXPORTER_ENDPOINT`, `OTEL_EXPORTER_OTLP_METRICS_ENDPOINT`, `OTEL_PROJECT_NAME`, `PHOENIX_API_KEY`, `OTEL_INCLUDE_CONTENT` | Log và OTLP, trace và metric cấu hình riêng. Trace app nối thêm `/v1/traces`, metric cần URL đầy đủ có `/v1/metrics`. Chỉ bật trace nội dung khi debug local. |
| `EVAL_JUDGE_MODEL` | Model chấm ngôn ngữ cho eval, dùng ngoài runtime chat. |

## Build & Deployment

```bash
uv sync --locked
docker build -t vingo-agent:local .
```

Push `main` hoặc manual dispatch build GHCR bằng SHA 12 ký tự và alias `staging`. Deploy job self-hosted SSH vào `~/vingo`, dùng lock chung, pull `agent`, chạy `alembic upgrade head` trong container one-off rồi recreate Agent. Khi `DEPLOY_HOST` rỗng, workflow bỏ qua bước SSH. Repo hiện chưa có workflow production cho Agent. [System Deployment](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/system/SYSTEM_DEPLOYMENT.md)

## Database Migration

Local chạy `uv run alembic upgrade head` (có thể khởi tạo role local bằng `scripts/local_agent_role.sql`). Trên stack, workflow chạy lệnh dưới đây sau khi chọn `AGENT_TAG` và pull image đích.

```bash
docker compose run --rm -T --no-deps agent alembic upgrade head </dev/null
```

Revision được ghi trong schema `agent`. Đặt owner schema là role Agent. Revision `0001` vẫn chạy `CREATE SCHEMA IF NOT EXISTS agent`, vì vậy trên DB mới role migrate cần quyền `CREATE` trên database trong lần chạy đầu, kể cả khi schema đã được tạo. DBA có thể cấp tạm rồi thu hồi sau khi chạy. Các lần nâng từ revision đã ghi dùng quyền DDL trong schema theo migration tương ứng. Đảm bảo migration tương thích phiên bản Agent còn chạy trong lúc tiến trình mới áp DDL.

## Post-deployment Verification

```bash
docker compose ps agent
docker inspect -f '{{.State.Health.Status}}' "$(docker compose ps -q agent)"
docker compose logs --tail 100 agent
```

Healthcheck Docker gọi `/health`. Kiểm tra thêm hội thoại thật qua Web/Backend để xác nhận token, đường kết nối, PostgreSQL và model. Kiểm tra thêm confirm và Admin draft ở sandbox nếu release đụng tool/workflow.

## Monitoring & Logging

Theo dõi JSON log, trace outcome của turn, tool, execution và metric fallback. Có thể chạy Phoenix local bằng `docker compose -f compose.dev.yaml up -d phoenix`. Compose dev chỉ cung cấp Phoenix, với authenticator tắt. Stack chung chưa mang theo collector/dashboard production.

## Backup & Recovery

Sao lưu schema `agent` cùng PostgreSQL của hệ thống và kiểm quyền role khi restore. Repo chưa có backup job, RPO/RTO hoặc restore drill. Khôi phục chat và dữ liệu nghiệp vụ về thời điểm khác nhau có thể để lại proposal hoặc execution trỏ đến trạng thái Backend khác. Sau restore, đối chiếu các action còn dở trước khi thực thi tiếp.

## Rollback

Có thể quay image bằng `AGENT_TAG` đã xác minh tương thích với schema hiện tại. Workflow chưa có bước rollback. Alembic có một số hàm `downgrade` xóa column hoặc bảng. Cần duyệt migration và thử trên bản sao DB trước khi dùng downgrade hoặc restore.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Container healthy nhưng chat lỗi | `BACKEND_URL`, Agent token secret, role schema và model keys. Endpoint `/health` không probe các dependency này. |
| `TURN_IN_PROGRESS` hoặc timeout | Lease hiện tại, stream cũ, deadline, giới hạn tool/model và provider logs. |
| `EXECUTION_UNKNOWN` | Đọc lại conversation/turn và kiểm tra trạng thái nghiệp vụ tại Backend trước khi thực hiện lại. |
| Không có trace | API key, endpoint OTLP/HTTP, network và biến môi trường của container. |
