# AGENTS.md · vingo-agent

## Repository Scope

Agent chạy Buyer Chat và Admin Copilot sau Backend chat proxy. Agent sở hữu turn, message, context, proposal và execution. Backend quyết định quyền và trạng thái nghiệp vụ. Model giải thích, gọi tool đúng role và đề xuất thao tác.

| Change                                     | Reference                                                                                                                  |
| ------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------- |
| LLM, system prompt, Agent Loop và fallback | [Agent Architecture](docs/ARCHITECTURE.md#agent-loop--system-prompt)                                                       |
| Tool input, projection và UI block         | [Tool Schemas](docs/appendix/TOOL_SCHEMAS.md) · [Tool Output Schemas](docs/appendix/TOOL_OUTPUT_SCHEMAS.md)                |
| Confirmation, execution, lookup            | [Tool Execution](docs/appendix/TOOL_EXECUTION.md)                                                                          |
| HTTP, SSE, draft, block                    | [Internal API](docs/appendix/INTERNAL_API.md) · [Wire Schemas](docs/appendix/WIRE_SCHEMAS.md)                              |
| Context, schema và migration               | [Data Architecture](docs/ARCHITECTURE.md#data-architecture--caching) · [Deployment](docs/DEPLOYMENT.md#database-migration) |
| Observability và eval                      | [Evaluation Runbook](docs/ARCHITECTURE.md#evaluation-runbook)                                                              |

Khi code, Backend contract và tài liệu mâu thuẫn, nêu rõ điểm lệch và hỏi trước khi đổi hành vi.

## Development Commands

Chạy tại thư mục gốc. Dùng Python 3.12 và uv theo `pyproject.toml`, `uv.lock` và CI.

| Task                                 | Command                                                                                |
| ------------------------------------ | -------------------------------------------------------------------------------------- |
| Install locked dependencies          | `uv sync --locked`                                                                     |
| Apply local migrations               | `uv run alembic upgrade head`                                                          |
| Check formatting and lint            | `uv run ruff format --check .` và `uv run ruff check .`                                |
| Run CI unit tests                    | `uv run pytest tests/unit -m "not eval"`                                               |
| Run CI integration tests             | `uv run pytest tests/integration -m "not eval"`                                        |
| Verify the Backend operation mapping | `uv run python scripts/sync_contract.py ../vingo-backend/contracts/vingo-openapi.yaml` |

Dùng Docker cho integration. Khởi động theo [Getting Started](README.md#getting-started). Live eval dùng DB test riêng theo [Evaluation Runbook](docs/ARCHITECTURE.md#evaluation-runbook).

## Tool and Contract Changes

1. Xác định role, tài nguyên, tham số công khai, projection và cách Web nhận kết quả. Dùng docstring tool làm description cho model và ghi `→ operationId` khi có Backend operation.
2. Đăng ký đúng role trong `agents/registry.py`. Giữ strict validation và kiểm `ResourceRef` cho ID theo scope. Dùng principal, role, host, URL và dữ liệu nhạy cảm từ code.
3. Mọi Backend call đi qua `clients/backend.py` và allowlist `OPERATIONS`. Nếu thêm operation, so method/path với hợp đồng Backend rồi chạy `scripts/sync_contract.py`. Tách đọc/preview, draft staging và mutation sau confirm.
4. Đưa dữ liệu lên model qua projection/allowlist. Dựng structured block bằng code và giữ schema SSE tương thích với Backend/Web. Giữ payment link, QR và dữ liệu người mua theo đường truyền đã được chỉ định.
5. Cập nhật test registry, schema, projection, block và hành vi lỗi bị tác động. Cập nhật các phụ lục khi hợp đồng thay đổi.

## Safety and Execution

- Giữ owner/role check ở API và action service. Từ chối ID sai scope hoặc thẻ hết hạn/sai version. Áp `AGENT_DISABLED_TOOLS` khi đăng ký và thực thi theo policy.
- Model tạo proposal, còn nghiệp vụ ghi chạy qua execution sau xác nhận. Confirm bằng text cần là tool call đầu và khớp pending action đang hiển thị. Form hoặc phrase bắt buộc đi qua nút xác nhận theo action. Draft staging chỉ chuẩn bị venue import, complete mới đi qua execution.
- Giữ action snapshot, lock order, transaction ngắn và CAS theo state/version. Commit claim trước khi gọi Backend. Chọn retry, read-back hoặc giữ `UNKNOWN` theo từng spec. Giữ semantics idempotency của từng operation.
- System prompt và dữ liệu Backend là các đầu vào khác nhau. Giữ guardrails lọc input/output, kiểm references và giới hạn tool/model/context. Bộ eval an toàn nằm trong `evals/cases/safety.yaml`.
- Agent token chỉ dùng trong request. Buyer form đi thẳng qua luồng confirm sang Backend. Dùng `log_event` với allowlist. Giữ secret, token, body và nội dung nhạy cảm ngoài log/trace. `OTEL_INCLUDE_CONTENT` chỉ dùng theo chính sách debug local của repo.

## Persistence, Prompts and Style

- Migration dùng Alembic revision mới và DDL viết cứng. Giữ revision đã commit. Đồng bộ `persistence/models.py` với schema.
- Prompt runtime ở `src/vingo_agent/prompts/`. Khi đổi có chủ đích, cập nhật snapshot cùng role ở `tests/unit/fixtures/prompts/` và chạy test kiểm prompt. Giữ độc lập fixture với file runtime tại thời điểm test chạy.
- Dùng `datetime` có timezone và giá tiền `int` VND. Tên code tiếng Anh. Giữ thư viện đã chọn, hỏi trước khi thêm dependency vào `pyproject.toml`.
- Chạy Ruff và suite CI unit. Chạy integration khi đổi HTTP/SSE, persistence, migration hoặc execution. Với thay đổi tool/guardrail, kiểm test liên quan và báo rõ kết quả eval. Giữ test hiện có và phân biệt kết quả CI với gate eval.
- Bỏ các dòng attribution `Co-Authored-By` và `Generated with Codex` khỏi commit và PR description.
