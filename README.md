![Vingo Agent](docs/assets/readme-banner.svg)

# Vingo Agent

Runtime AI nội bộ của **Vingo** cho Buyer Chat và Admin Copilot. Agent chạy hội thoại tiếng Việt, gọi tool theo role và stream text cùng UI block. Trạng thái hội thoại và action lưu trong schema `agent`. Backend tiếp tục sở hữu đơn, ghế, thanh toán và vé.

[Quickstart](#getting-started) · [Tool Schemas](docs/appendix/TOOL_SCHEMAS.md) · [Internal API](docs/appendix/INTERNAL_API.md) · [Architecture](docs/ARCHITECTURE.md) · [Deployment](docs/DEPLOYMENT.md)

## Product Capabilities

| Surface          | What It Does                                                                                                       |
| ---------------- | ------------------------------------------------------------------------------------------------------------------ |
| Buyer Chat       | Tìm sự kiện, xem suất, khu, ghế, đơn và vé. Đề xuất giữ chỗ, tạo thanh toán, hủy đơn và gửi lại vé.                |
| Admin Copilot    | Đọc catalog, báo cáo, check-in, audit và đơn/vé. Mở draft form cho sân, sự kiện, suất và giá.                      |
| Agent Runtime    | Tách system prompt và tool registry theo role, áp giới hạn, lọc dữ liệu, compact context và chọn fallback khi cần. |
| Action Execution | Lưu proposal chờ confirm, kiểm owner/version/hạn, thực thi và tra lại kết quả chưa rõ theo từng operation.         |

## Architecture at a Glance

```mermaid
flowchart LR
    B["Backend"] <-->|"Chat SSE"| T["Agent Loop"]
    T <--> M["Model"]
    T --> U["Tools"]
    U -->|"Read"| B
    B -->|"Button confirm"| E["Execution"]
    U -->|"Text confirm"| E
    E -->|"Write"| B
    T --> P[("Agent Schema")]
    E --> P
```

Model nhận tool output đã qua projection. Browser nhận UI block và trạng thái turn qua Backend proxy. Mutation nghiệp vụ đi qua xác nhận và cơ chế execution. [Agent Architecture](docs/ARCHITECTURE.md) · [Tool Execution](docs/appendix/TOOL_EXECUTION.md)

| Layer        | Technology                                        |
| ------------ | ------------------------------------------------- |
| Runtime      | Python 3.12, uv, FastAPI, Uvicorn                 |
| Agent Loop   | PydanticAI, Pydantic, HTTPX                       |
| Persistence  | PostgreSQL 18, SQLAlchemy async, asyncpg, Alembic |
| Verification | Ruff, pytest, Testcontainers, eval runner         |

## Getting Started

Cần **Python 3.12**, uv, PostgreSQL 18 và một Backend đã chạy. Để gửi hội thoại thật, chuẩn bị quyền dùng model và key của provider tương ứng. Cổng mặc định `8090`.

### 1. Prepare Environment

```bash
uv sync --locked
cp -n .env.example .env
```

| Setting                | Local Requirement                                                             |
| ---------------------- | ----------------------------------------------------------------------------- |
| `DATABASE_URL`         | URL `postgresql+asyncpg://…` dùng role được cấp quyền migrate schema `agent`. |
| `BACKEND_URL`          | Base URL có `/api/v1`. Local mặc định `http://localhost:8080/api/v1`.         |
| `AGENT_TOKEN_SECRET`   | Cùng giá trị với Backend, ít nhất 32 byte UTF-8.                              |
| `AGENT_MODEL`          | Model chính theo cú pháp `provider:model` và API key của provider.            |
| `AGENT_FALLBACK_MODEL` | Model dự phòng và key tương ứng. Để trống nếu tắt fallback.                   |

Tạo role/schema và cấp quyền cho lần migration đầu theo [System Local Integration](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/system/SYSTEM_DEPLOYMENT.md#local-integration) (hoặc chạy `scripts/local_agent_role.sql`).

### 2. Migrate and Start

```bash
uv run alembic upgrade head
uv run --env-file .env uvicorn vingo_agent.api.app:app --host 127.0.0.1 --port 8090 --reload --reload-dir src
```

`--env-file .env` đưa các key provider vào process để model SDK sử dụng.

### 3. Verify the Integration

```bash
curl -fsS http://localhost:8090/health
```

`/health` kiểm tiến trình đang nghe. Để kiểm database, token, model và stream cùng lúc, mở `/vingo` trên Web, đăng nhập bằng tài khoản test và gửi câu hỏi tìm sự kiện. Admin kiểm Copilot tại `/admin/copilot`.

## Runtime Interfaces

| Surface         | Contract                                                                                     |
| --------------- | -------------------------------------------------------------------------------------------- |
| Backend → Agent | `/internal/v1` cho conversation, message, upload và action. Backend cấp Bearer agent token.  |
| Agent → Backend | Allowlist operation trên `/api/v1`. Client có policy riêng cho read, draft staging và write. |
| Tool → Model    | Input schema strict theo role. Output có envelope kèm projection hoặc mã lỗi.                |
| Agent → Web     | Chat SSE qua Backend proxy, gồm text, block, notice và terminal event.                       |

Tra loại frame và schema của mỗi object tại [Internal API](docs/appendix/INTERNAL_API.md), [Wire Schemas](docs/appendix/WIRE_SCHEMAS.md) và [Tool Output Schemas](docs/appendix/TOOL_OUTPUT_SCHEMAS.md).

## Operational Settings

| Settings                                                        | Purpose                                                |
| --------------------------------------------------------------- | ------------------------------------------------------ |
| `TURN_DEADLINE_S`, `LEASE_S`                                    | Giới hạn thời gian turn và thời hạn giữ slot.          |
| `MAX_MODEL_CALLS`, `MAX_TOOL_CALLS`, `MAX_INPUT_CHARS`          | Giới hạn công việc và nhập liệu trong turn.            |
| `AGENT_DISABLED_TOOLS`                                          | Danh sách tool bị tắt, phân tách bằng dấu phẩy.        |
| `OTEL_EXPORTER_ENDPOINT`, `OTEL_EXPORTER_OTLP_METRICS_ENDPOINT` | Xuất trace và metric theo cấu hình của từng collector. |

Các giá trị mặc định và điều kiện deploy nằm trong [Agent Deployment](docs/DEPLOYMENT.md#environment-configuration).

## Project Structure

| Path                                                      | Responsibility                                         |
| --------------------------------------------------------- | ------------------------------------------------------ |
| `src/vingo_agent/api/`, `src/vingo_agent/agents/`         | FastAPI, SSE, Agent Loop và registry.                  |
| `src/vingo_agent/tools/`, `src/vingo_agent/actions/`      | Tools, projections, blocks, confirmation và execution. |
| `src/vingo_agent/clients/`, `src/vingo_agent/guardrails/` | Backend client và kiểm dữ liệu.                        |
| `src/vingo_agent/context/`, `src/vingo_agent/prompts/`    | Context và system prompt theo role.                    |
| `src/vingo_agent/persistence/`, `migrations/`             | Bảng Agent và Alembic migrations.                      |
| `tests/`, `evals/`                                        | Kiểm thử hồi quy và đánh giá Agent.                    |

## Running Tests

```bash
uv run ruff format --check .
uv run ruff check .
uv run pytest tests/unit -m "not eval"
uv run pytest tests/integration -m "not eval"
uv run python scripts/sync_contract.py ../vingo-backend/contracts/vingo-openapi.yaml
```

Integration cần Docker. Lệnh cuối dùng Backend checkout cạnh Agent để đối chiếu operation mapping. Để kiểm coverage của tool và guardrails, chạy `uv run python -m evals.coverage`. Chạy bộ eval trên model thật theo [Evaluation Runbook](docs/ARCHITECTURE.md#evaluation-runbook).

## Troubleshooting

| Symptom                           | First Check                                                                          |
| --------------------------------- | ------------------------------------------------------------------------------------ |
| Health đạt nhưng gửi tin lỗi      | Kiểm `DATABASE_URL`, schema `agent`, shared secret, `BACKEND_URL` và key model.      |
| `TURN_IN_PROGRESS`                | Kiểm stream trước đó, lease hiện tại và deadline.                                    |
| `EXECUTION_UNKNOWN`               | Đọc lại kết quả turn và kiểm trạng thái nghiệp vụ ở Backend trước khi thực hiện lại. |
| Trace hoặc metric không xuất hiện | Kiểm endpoint trace/metric, quyền và log của collector.                              |

## Documentation

| Need                                      | Start Here                                                                                                  |
| ----------------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| Agent Loop, prompt, context và guardrails | [Agent Architecture](docs/ARCHITECTURE.md)                                                                  |
| Từng description, input và output tool    | [Tool Schemas](docs/appendix/TOOL_SCHEMAS.md) · [Tool Output Schemas](docs/appendix/TOOL_OUTPUT_SCHEMAS.md) |
| Confirmation, lookup và idempotency       | [Tool Execution](docs/appendix/TOOL_EXECUTION.md)                                                           |
| Internal HTTP, SSE và UI blocks           | [Internal API](docs/appendix/INTERNAL_API.md) · [Wire Schemas](docs/appendix/WIRE_SCHEMAS.md)               |
| Vận hành hoặc đóng góp code               | [Agent Deployment](docs/DEPLOYMENT.md) · [Contributor Rules](AGENTS.md)                                     |
