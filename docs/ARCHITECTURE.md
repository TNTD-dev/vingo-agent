# Agent Architecture

## Contents

- [Runtime configuration](#runtime-configuration) and [internal protocol](#internal-http-and-sse-contract)
- [Agent Loop](#agent-loop--system-prompt) and [guardrails](#tools-guardrails--authorization)
- [Action execution](#action-execution--concurrency) and [conversation storage](#data-architecture--caching)
- [Observability](#observability--evaluation) and [Evaluation Runbook](#evaluation-runbook)

## Architecture Overview

FastAPI cung cấp chat API nội bộ dưới `/internal/v1`. PostgreSQL giữ trạng thái hội thoại. PydanticAI điều phối model và tools. Backend sở hữu dữ liệu nghiệp vụ và xác thực phiên.

### Agent Components (C4 Level 3)

```mermaid
---
config:
  flowchart:
    rankSpacing: 27
    nodeSpacing: 24
    padding: 10
    wrappingWidth: 200
---
flowchart TB
    Proxy["Backend Chat Proxy"]
    Model["Primary and fallback models"]
    Rest["Backend Business API"]
    Data[("PostgreSQL agent schema")]

    subgraph Agent["Agent Runtime"]
        HTTP["FastAPI<br/>Agent token, roles and SSE"]
        Turn["Turn Orchestrator<br/>Command, lease and context"]
        Runner["PydanticAI<br/>Role prompt and tool loop"]
        Tools["Role-based Tools<br/>Validation, projection and UI blocks"]
        Actions["Action Engine<br/>Snapshot, confirmation and execution"]
        Client["Backend Client<br/>Operation allowlist"]
    end

    Proxy <-->|"Internal request and SSE"| HTTP
    HTTP --> Turn & Actions
    Turn --> Runner
    Runner <-->|"Model calls"| Model
    Runner --> Tools
    Tools -->|"Read or draft"| Client
    Tools -->|"Proposal or text decision"| Actions
    Actions -->|"Approved request"| Client
    Client -->|"REST with agent token"| Rest
    Turn & Actions -->|"Short SQL transactions"| Data
```

### Runtime Configuration

Cấu hình của FastAPI tập trung ở `Settings` và được cache theo process. Settings đọc môi trường và `.env`. Provider SDK lấy key trong process env. Local cần truyền env khi chạy Uvicorn, còn Compose truyền qua `.env.agent`. [Agent Deployment](DEPLOYMENT.md#environment-configuration)

| Setting | Default and role |
| --- | --- |
| `DATABASE_URL` | Kết nối PostgreSQL qua asyncpg; schema `agent`. SQLAlchemy async engine bật `pool_pre_ping`. Alembic giữ revision bên trong schema Agent. |
| `BACKEND_URL` | `http://localhost:8080/api/v1` local, `http://api:8080/api/v1` theo cấu hình mạng Compose. Đây là nguồn dữ liệu nghiệp vụ cho tools. |
| `AGENT_TOKEN_SECRET` | Mặc định rỗng. Request internal cần chuỗi chung Backend/Agent, tối thiểu 32 byte UTF-8. |
| `AGENT_MODEL` and `AGENT_FALLBACK_MODEL` | Mặc định `openai:gpt-6-luna` và `deepseek:deepseek-flash`. Đây là ID được cấu hình, quyền dùng và chất lượng model live cần kiểm trên môi trường đích. Fallback rỗng thì tắt. |
| `TURN_DEADLINE_S` and `LEASE_S` | 120 và 150 giây. Deadline giới hạn lượt xử lý; lease giữ slot hội thoại lâu hơn để lượt khác không vào giữa. |
| `MAX_MODEL_CALLS`, `MAX_TOOL_CALLS` and `MAX_INPUT_CHARS` | 20 model call, 40 tool call, 4.000 ký tự input. Tóm tắt context dùng chung usage budget; wrapper đếm cả tool bị chặn. |
| `CONTEXT_WINDOW_TOKENS`, `OUTPUT_RESERVED_TOKENS` and `COMPACT_RATIO` | 128.000, 8.192 và 0,8. Budget input mặc định 119.808 token; khoảng 95.846 token là ngưỡng bắt đầu compact theo ước lượng. |
| `DEFAULT_CHARS_PER_TOKEN` | 2,5 khi chưa có quan sát. Estimator cập nhật theo input usage và kích thước request/schema. |
| `AGENT_DISABLED_TOOLS` | Mặc định rỗng, danh sách cách bằng dấu phẩy. Runtime lọc khi đăng ký và action kiểm lại tool trước khi thực thi. |
| `LOG_LEVEL` and OTLP inputs | INFO mặc định. Trace/metrics exporter chỉ bật khi có endpoint. Trace nội dung mặc định tắt. |

Runtime dùng Python 3.12 và PydanticAI 2.74.0. Image chạy Uvicorn trên `8090`, với `--no-access-log`. `GET /health` trả `{"status":"ok"}` và chỉ chứng minh process phục vụ HTTP. `/docs` và `/redoc` tắt. Kubernetes, queue hoặc gateway LLM riêng không nằm trong Compose đã đăng ký.

## Components & Responsibilities

| Component | Responsibility |
| --- | --- |
| FastAPI, SSE | Hội thoại, gửi tin, upload SVG cho Admin, xác nhận/từ chối proposal và đọc lại turn. |
| Agent Loop, factory | Chọn prompt/tool theo role, quản lý turn, context, model calls, fallback và stream. |
| Tools and Backend client | Đọc API theo allowlist, chuẩn hóa kết quả cho model và tạo block cho Web. |
| Proposal and execution | Lưu snapshot, kiểm quyền và version, thực thi hoặc tra lại kết quả theo từng operation. |
| Persistence and observability | Lưu trạng thái hội thoại, giao dịch ngắn, log, traces và metric fallback. |

### Internal HTTP and SSE Contract

Tra body, HTTP status, payload theo từng event và các operation outbound trong [Agent Internal API](appendix/INTERNAL_API.md). [Agent Wire Schemas](appendix/WIRE_SCHEMAS.md) cung cấp field và ràng buộc của từng block, draft và response.

Các route sau dùng prefix `/internal/v1` và Bearer agent token do Backend tạo. Browser tương tác qua API chat công khai của Backend.

| Method and route | Input and result |
| --- | --- |
| `POST /conversations` | Tạo conversation cho owner/role từ token. Trả `201` với `conversation_id` và `role`. |
| `GET /conversations/{id}` | Kiểm ownership và role, trả history theo `seq` và pending action còn hạn. Có thể đối soát các execution chưa rõ trước khi trả. |
| `POST /conversations/{id}/messages` | `command_id` và `text` bắt buộc. Hỗ trợ `selection`, `selection_lines`, `visible_action`, `upload_ids` và một draft Admin. Thành công stream SSE. |
| `POST /actions/{id}/confirm` | `command_id`, `version`, tùy action có `buyer` hoặc `confirm_phrase`. Trả SSE từ execution hoặc refusal theo protocol. |
| `POST /actions/{id}/reject` | Nhận `command_id`, `version`. Trả JSON state của action; service kiểm ownership, role và version. |
| `GET /turns/{id}` | Trả `turn_id`, `state`, text và blocks đã lưu. Dùng khi cần đọc kết quả cuối. |
| `POST /uploads` | Chỉ `ADMIN`. Một multipart field `file` kiểu `image/svg+xml`, tối đa 10 MiB. Trả `upload_id`, `kind` và size. |

SSE ghi `event: <type>` và `data: <JSON>`. JSON envelope có `turn_id`, `seq`, `type`, `payload`. `seq` tăng trong turn, frame không có SSE `id:` dùng cho replay từng frame. State và blocks đã lưu là điểm phục hồi.

| Event | Meaning |
| --- | --- |
| `turn.started` | Turn đã mở stream. |
| `progress` | Model bắt đầu tool hoặc action đang tiến hành; `step` có thể là `SEARCHING`, `READING`, `PROPOSING`, `EXECUTING`. |
| `text.delta` and `text.reset` | Delta văn bản. Khi fallback giữa stream, `keep_chars` giữ lại prefix đã xác định và bỏ phần attempt bị thay. |
| `block` and `notice` | Block typed do code dựng, hoặc notice INFO/WARN. |
| `turn.completed` or `turn.failed` | Terminal event của turn chạy đến khi kết thúc stream. Completion có state, failure có `code`. Transport ngắt có thể khiến client không nhận terminal frame. |

Validation request ở FastAPI trả `422 VALIDATION_ERROR`. Input rỗng/control characters trả `400`, input vượt kích thước trả `413`. Conversation khác owner trả `404`; cùng owner nhưng role không khớp trả `403`. Trùng key khác nội dung hoặc tranh slot chạy trả `409`. `FORM_REQUIRED` và `CONFIRM_PHRASE_REQUIRED` trong confirm đi theo SSE refusal. Backend áp quy tắc map HTTP lỗi riêng.

## Agent Loop & System Prompt

1. Route xác thực principal, kiểm owner/role và giới hạn dữ liệu gửi kèm. Orchestrator dùng `command_id` và hash để phân biệt retry cùng payload với request xung đột. Lease trên conversation giới hạn số turn chạy đồng thời, có cleanup khi stream kết thúc hoặc ngắt.
2. `build_agent` nạp prompt tĩnh từ `buyer.md` hoặc `admin.md` và đăng ký tool theo role. Context builder thêm lịch sử, summary, thời điểm, pending action, kết quả chưa thấy và dữ liệu form phù hợp. Tool schemas nằm trong ngân sách context.
3. Agent Loop nhận text/tool call từ model rồi chạy tools qua wrapper có validation. Code dựng SSE text, progress, notices, blocks và trạng thái turn, lưu kết quả cuối để có thể đọc qua API. Model fallback xử lý nhóm lỗi được cho phép, kể cả một số lỗi giữa stream. Khi cần, SSE `text.reset` yêu cầu Web bỏ phần text đã stream từ attempt cũ.

### Streaming Turn

```mermaid
---
config:
  sequence:
    actorMargin: 38
    width: 130
    messageMargin: 30
    wrap: true
---
sequenceDiagram
    autonumber
    participant W as Web
    participant B as Backend Chat Proxy
    participant A as Agent Runtime
    participant D as Agent DB
    participant M as Model

    W->>B: POST chat message with command_id and session cookie
    B->>B: Validate session and issue agent token
    B->>A: POST internal message with Bearer token
    A->>A: Verify token, role and conversation ownership
    A->>D: Register command and claim conversation lease
    alt Command conflicts or another turn holds the lease
        A-->>B: 409 before opening SSE
        B-->>W: API error
    else Same command already finished
        A-->>W: Replay final turn as SSE via Backend
    else New turn
        A->>A: Validate and redact message
        A-->>W: turn.started via Backend
        A->>D: Read history, summary and references
        loop While the model requests tools
            A->>M: Role prompt, tools and conversation context
            M-->>A: Tool call
            A->>A: Validate tool arguments and any resource reference
            opt A read or draft operation needs business data
                A->>B: Call allowlisted REST operation with agent token
                B-->>A: Business result
            end
            A->>M: Filtered tool result in the next request
            A-->>W: progress, block or notice via Backend
        end
        M-->>A: Final model response
        A-->>W: text.delta via Backend
        A->>D: Save final turn state and release lease
        A-->>W: turn.completed or turn.failed via Backend
    end
```

Lặp `command_id` cùng payload sau khi turn đã kết thúc có thể tái dựng SSE từ kết quả cuối. `GET /api/v1/chat/turns/{turn_id}` qua Backend đọc turn đã lưu. Text có thể stream sớm, trước khi model kết thúc các tool call. Worker của Backend dùng luồng sự kiện nghiệp vụ riêng.

### Instruction and Context Boundaries

- `buyer.md` định hướng tìm sự kiện, chọn suất/khu, xác nhận giữ chỗ, thanh toán và tra đơn/vé. `admin.md` định hướng đọc báo cáo và các bước venue/event/showtime/pricing bằng form và tool. Việc mở quyền ở runtime do registry và service quyết định. Hai file trong `src/vingo_agent/prompts/` là dữ liệu ứng dụng mà `load_prompt` đọc lúc chạy.
- Context builder chuyển summary và lịch sử thành model messages, giữ các cặp tool call/result hợp lệ. Nó thêm thời gian `Asia/Ho_Chi_Minh`, pending action, kết quả chưa thấy, form đang mở và text đã xử lý.
- Form Admin được validate thành draft typed. Context cho model có chỉ dẫn về loại form; code giữ dữ liệu draft để tool dựng request. `selection` kiểm ID theo `resource_ref` đã ghi nhận (ID không khớp bị bỏ qua kèm notice); riêng `selection_lines` ghi nhận ID khu/ghế từ sơ đồ vào `resource_ref` và được đối chiếu lại qua Backend trong `propose_hold_seats`.
- Context compaction chạy trước model và có thể chạy lại khi hội thoại tăng trong loop. Summary lưu `covered_through_seq`, cung cấp ngữ cảnh cũ cho lượt sau. Những gì được gọi là caching trong triển khai gồm settings/engine cache trong process và summary trong PostgreSQL; không có service cache tool độc lập.

## Tools, Guardrails & Authorization

| Control | Implementation |
| --- | --- |
| Identity | Kiểm token HS256 với issuer/audience, subject, session ID và TTL 5 phút. Kiểm owner và role ở conversation/action. Backend kiểm phiên khi Agent gọi REST. |
| Inputs and references | Giới hạn input, che mẫu PII/bí mật đã biết, validate tool args bằng schema strict. Tool yêu cầu reference được ghi nhận trong conversation ở những tham số định danh tương ứng. |
| Tools and payload | Registry theo BUYER/ADMIN, lọc theo `AGENT_DISABLED_TOOLS`. `BackendClient` kiểm operation allowlist. Projections và schema bounds lọc kết quả cho model. Các block do code tạo cho Web. |
| Writes and decisions | Lệnh ghi nghiệp vụ dùng snapshot proposal. Staging nhập SVG có thể tạo/sửa bản nháp và upload trước xác nhận. Các thao tác hoàn tất đi qua luồng execution. |
| Limits | Mặc định 120 giây, tối đa 20 model call và 40 tool call mỗi turn. Wrapper đếm cả call bị chặn và chặn đề xuất tiếp theo sau khi một proposal được tạo thành công. Form hoặc câu xác nhận bắt buộc được kiểm tại action. |

### Guardrails by Stage

```mermaid
---
config:
  flowchart:
    rankSpacing: 27
    nodeSpacing: 24
    padding: 10
    wrappingWidth: 200
---
flowchart TB
    subgraph Input["Message ingress"]
        A["Verify agent token,<br/>owner and role"]
        B["Validate input and<br/>redact sensitive patterns"]
        A --> B
    end
    subgraph Calls["Tool call"]
        C["Role tool registry<br/>and per-turn limits"]
        D["Strict arguments and<br/>known resource references"]
        E["Backend operation allowlist"]
        C --> D --> E
    end
    subgraph Results["Tool result"]
        F["Project allowlisted fields<br/>and bound size"]
        G["Filtered facts to model"]
        H["Code-generated block to Web"]
        F --> G
    end
    subgraph Actions["Action confirmation"]
        I["Text decision checks visible action<br/>and first-call rule"]
        J["Button can supply form<br/>or confirmation phrase"]
        K["Check role, state and version<br/>before claiming execution"]
        I & J --> K
    end
    B -.-> C
    E --> F & H
```

Projection bỏ các trường nhạy cảm khỏi dữ liệu tool gửi model, gồm QR token, payment URL và thông tin liên hệ. Kết quả qua `bound_result` có giới hạn 32.000 byte. Những block cần QR hoặc payment URL đi theo đường dành cho Web.

### Tool Families and Backend Access

[Tool Schemas](appendix/TOOL_SCHEMAS.md) mô tả description, input, model output và UI block của từng tool theo role. [Tool Output Schemas](appendix/TOOL_OUTPUT_SCHEMAS.md) ghi các projection và envelope. Policy của từng operation nằm trong [Tool Execution Appendix](appendix/TOOL_EXECUTION.md).

| Tool family | Behavior boundary |
| --- | --- |
| Buyer read | Tìm catalog/availability, xem profile, đơn, payment và vé. Tool chiếu field cần cho model và đăng ký reference với conversation. |
| Buyer proposal | Đề xuất giữ chỗ, tạo payment, hủy đơn và gửi lại vé. `propose_hold_seats` có `more_zones`, tối đa 10 khu trong một đề xuất, có thể trộn ghế và vé đứng. Giữ chỗ thật bắt đầu sau confirm. Form buyer gửi ở request xác nhận payment, không được dùng làm input model. |
| Admin read | Đọc dashboard/metrics, venue/layout, sự kiện, đơn, vé, check-in và audit. Tool và query scope thuộc role ADMIN. |
| Admin workflow and proposal | Mở form, preview import và giá, tạo đề xuất sân/layout, event, showtime, giá, publish, visibility, zone sales, seat blocking, cancel và resend. Upload/patch draft có thể gọi API Backend trước confirm; hoàn tất catalog đi qua execution. |
| Decision tools | `confirm_pending_action` và `reject_pending_action` xử lý text với `visible_action` đúng ID/version ở tool call đầu. Action cần form hoặc cụm xác nhận dùng nút. |

`BackendClient` lấy method/path từ `OPERATIONS` và chuẩn hóa path UUID. Client timeout 10 giây, tắt redirect. Read thường có tối đa ba lần gọi nếu HTTP `429` hoặc `5xx`, backoff 250 ms rồi 500 ms và ưu tiên `Retry-After` dài hơn. Lỗi transport của read trả `BACKEND_UNAVAILABLE` để tool/orchestrator xử lý. Draft staging chỉ gửi một lần. Write gửi qua execution policy và không có retry mặc định ở HTTP client.

## Action Execution & Concurrency

Xem các nhánh retry khi mất response và cách đối chiếu order ở [Retry after Chat Confirmation](https://github.com/TNTD-dev/vingo-backend/blob/develop/docs/system/appendix/CRITICAL_FLOWS.md#retry-after-chat-confirmation).

- Confirm qua nút chạy service xác nhận trực tiếp. Confirm bằng tin nhắn đi qua tool quyết định ở call đầu tiên và yêu cầu `visible_action` khớp đề xuất đang chờ, đúng version. Action cần form hoặc câu xác nhận riêng phải qua nút.
- Xác nhận dùng khóa hàng và compare-and-set theo state/version để claim execution. Transaction kết thúc trước khi gọi Backend. Request đồng thời đọc execution đã có. Các thao tác hỗ trợ idempotency giữ key trên execution. Khi kết quả không chắc chắn, Agent có thể tra lại theo policy từng operation và lưu `UNKNOWN` nếu thiếu bằng chứng. Tránh chạy lại mù với thao tác ghi.
- Kết quả chat có thể báo `EXECUTION_UNKNOWN` sau lỗi mạng hoặc timeout. Operator đối chiếu tài nguyên ở Backend trước khi gửi lại thao tác.

```mermaid
---
config:
  sequence:
    actorMargin: 38
    width: 130
    messageMargin: 30
    wrap: true
---
sequenceDiagram
    autonumber
    actor U as User
    participant R as Agent Action Engine
    participant D as PostgreSQL
    participant B as Backend API

    U->>R: Confirm stored action via Backend
    R->>D: Lock action and verify ownership, role, state and version
    alt Already claimed for this version
        R->>D: Read or wait for existing execution
        R-->>U: Stored result or EXECUTION_UNKNOWN
    else Valid pending action
        R->>D: Set CONFIRMED, create RUNNING execution and commit
        R->>B: Execute saved request using operation policy
        alt Backend returns a definite result
            B-->>R: Success or business refusal
            R->>D: Persist result
        else Response is uncertain
            R->>B: Reconcile if the operation has a lookup policy
            R->>D: Persist reconciled result or UNKNOWN
        end
        R-->>U: Result block via Backend
    else Invalid, expired or stale action
        R-->>U: Refusal, form requirement or confirmation requirement
    end
```

### Proposal, Turn and Execution State

| Entity | Transitions and recovery |
| --- | --- |
| `turn` | Tạo `RUNNING`; terminal state lưu `COMPLETED`, `AWAITING_CONFIRMATION` hoặc `FAILED`. Cùng `command_id` và hash đọc lại kết quả; cùng key khác payload trả conflict. Turn `RUNNING` còn lease trả `TURN_IN_PROGRESS`; turn cũ mất lease có thể chuyển `FAILED` khi retry. |
| `pending_action` | `PENDING` đến `CONFIRMED`, `REJECTED`, `EXPIRED` hoặc `SUPERSEDED`. Draft mới có thể thay proposal cũ theo chính sách. Kiểm state, expiry, version và role khi quyết định. |
| `execution` | `RUNNING` đến `SUCCEEDED`, `FAILED` hoặc `UNKNOWN`. Action chỉ được claim một lần bằng transaction. Request cạnh tranh đọc execution, có nhánh chờ tối đa 25 giây rồi trả unknown nếu chưa có kết quả. |
| `LookupMode.RETRY` | Đăng ký chỉ nếu spec cho phép retry. Dùng execution key cũ hoặc kiểm lại snapshot theo spec trước khi gửi. Hold và payment có idempotency tại Backend. |
| `LookupMode.READ` | Chỉ tra dấu hiệu thành công ở Backend. Thiếu bằng chứng giữ `UNKNOWN`. |
| `LookupMode.NONE` | Không tự khẳng định hoặc gửi lại sau kết quả mơ hồ. Các execution cần operator đối chiếu nếu còn `UNKNOWN`. |

TTL proposal giữ chỗ mặc định 5 phút, import layout 30 phút và đa số action còn lại 10 phút. Payment/hủy đơn dùng thời hạn theo nghiệp vụ order. Đây là TTL của thẻ xác nhận. Sau confirm, chính Backend đặt hạn giữ chỗ của đơn. Một số workflow catalog/giá gồm nhiều mutation và theo dõi bước đã làm; khi trả kết quả một phần, kiểm Backend trước lần thử lại.

### Persistence and Sensitive Data

Transaction SQLAlchemy ngắn và release connection trước lời gọi LLM/Backend. Conversation lease là hàng dữ liệu PostgreSQL, còn message sequence cấp dưới row lock conversation. Result cuối và projection phục vụ replay. Form buyer chỉ đi qua execution request; dữ liệu thanh toán được dựng thành block cho Web. UI có thể đọc lại block cuối qua hội thoại. Dữ liệu hội thoại không có dịch vụ memory/vector store riêng.

Upload chat giữ byte SVG tối đa 1 giờ, quota 8 upload còn hạn mỗi owner; nếu owner tải lại cùng nội dung SVG đang còn hạn thì hệ thống trả về `upload_id` cũ và không tính thêm quota. Một message gửi tối đa 4 upload ID và phải thuộc cùng owner. `save_upload` dọn upload hết hạn khi có upload mới; đọc luôn kiểm hạn. Hệ thống quản lý layout đã commit ở Backend catalog, không dùng `chat_upload` như kho file chính thức.

## Data Architecture & Caching

Schema `agent` lưu `conversation`, `turn`, `message`, `summary`, `resource_ref`, `pending_action`, `execution` và `chat_upload`. `command_id`, lease, sequence và action version hỗ trợ phối hợp request. Backend trả inventory, giá, đơn và vé qua REST.

Context compaction giữ ba turn gần nhất và tóm tắt phần cũ khi đạt ngưỡng token. Summary dùng cho ngữ cảnh, còn dữ liệu nghiệp vụ được đọc lại qua tools. Không có cache kết quả tool dùng chung, semantic cache hay prompt-cache policy khai báo ở runtime Agent. Cache nội bộ của provider nằm ngoài phạm vi kiểm chứng.

### Conversation ERD

```mermaid
erDiagram
    conversation ||--o{ turn : contains
    conversation ||--o{ message : orders
    turn o|--o{ message : produces
    conversation ||--o| summary : consolidates
    conversation ||--o{ resource_ref : authorizes
    conversation ||--o{ pending_action : proposes
    turn o|--o{ pending_action : originates
    pending_action ||--o| execution : claims

    conversation {
        uuid id PK
        uuid owner_id
        string role
        uuid active_turn_id
        timestamp active_until
    }
    turn {
        uuid id PK
        uuid conversation_id FK
        uuid command_id
        string command_hash
        string state
        jsonb final_text_and_blocks
    }
    message {
        uuid conversation_id PK, FK
        bigint seq PK
        uuid turn_id FK
        string kind
        jsonb content
    }
    summary {
        uuid conversation_id PK, FK
        bigint covered_through_seq
    }
    resource_ref {
        uuid conversation_id PK, FK
        string resource_type PK
        uuid resource_id PK
        string code
    }
    pending_action {
        uuid id PK
        uuid conversation_id FK
        string operation
        string state
        int version
        jsonb payload
        timestamp expires_at
    }
    execution {
        uuid action_id PK, FK
        uuid idempotency_key UK
        string state
        jsonb result
    }
```

`owner_id` và `resource_id` có ý nghĩa theo Backend hoặc theo loại resource, tùy bảng. Ràng buộc của Agent dùng `(conversation_id, command_id)` cho một command và partial unique index cho tối đa một `pending_action` ở trạng thái `PENDING` mỗi hội thoại. `chat_upload` lưu SVG theo owner và thời hạn riêng.

### Prompt Assembly and Compaction

```mermaid
---
config:
  flowchart:
    rankSpacing: 27
    nodeSpacing: 24
    padding: 10
    wrappingWidth: 200
---
flowchart TB
    Role["Role prompt and registered tool schemas"]
    History["Stored summary and recent conversation messages"]
    Current["Current time, pending action, draft context and new message"]
    Active["Tool calls and results from the current turn"]

    Role & History & Current & Active --> Context["Assemble model request"]
    Context --> Estimate{"Estimated input at or above compaction threshold?"}
    Estimate -->|"No"| Model["Call model"]
    Estimate -->|"Yes"| Compact["Summarize older turns and keep latest three"]
    Compact --> Save["Persist summary and estimate again"]
    Save --> Fits{"Below the compaction threshold?"}
    Fits -->|"Yes"| Model
    Fits -->|"No"| Error["CONTEXT_LIMIT"]
```

Mặc định ngưỡng compaction là 80% ngân sách input. Sau khi tóm tắt, code kiểm ngưỡng ngân sách trước khi gọi model. Các lượt gần nhất được giữ để bảo toàn mạch hội thoại. Các facts như giá, availability và trạng thái đơn cần lấy lại qua tool.

### Model Fallback

```mermaid
---
config:
  flowchart:
    rankSpacing: 27
    nodeSpacing: 24
    padding: 10
    wrappingWidth: 200
---
flowchart TB
    Primary["Call primary model"] --> Error{"Retry eligible?"}
    Primary -->|"Success"| Done["Use successful response"]
    Error -->|"No"| Failed["End turn with failure"]
    Error -->|"Yes, before text"| Fallback["Call configured fallback"]
    Error -->|"Yes, mid-stream and within limit"| Reset["Emit text.reset with keep_chars"]
    Reset --> Fallback
    Fallback -->|"Success"| Done
    Fallback -->|"Error"| Failed
```

## Observability & Evaluation

JSON log theo allowlist. OpenTelemetry export trace qua OTLP/HTTP khi cấu hình, metric `vingo.agent.model.fallbacks` có endpoint riêng. Trace mặc định lọc nội dung, bật debug nội dung chỉ khi exporter trỏ localhost. Eval có case Buyer/Admin, safety, lỗi/concurrency và LLM Judge cho chế độ real. CI chạy unit/integration với `-m "not eval"` và kiểm operation mapping. Coverage mapping và pytest stub không xác nhận chất lượng model live. [Evaluation Runbook](#evaluation-runbook)

### Evaluation Pipeline

```mermaid
---
config:
  flowchart:
    rankSpacing: 27
    nodeSpacing: 24
    padding: 10
    wrappingWidth: 200
---
flowchart TB
    Cases["Buyer, Admin, safety, fault and edge cases"] --> Mode{"Runner mode"}
    Mode -->|"pytest"| Pytest["Run linked test nodes"]
    Mode -->|"real"| Fixture["Reset dedicated fixtures and verify actor"]
    Fixture --> Agent["Run Agent with Backend test data and live model"]
    Agent --> Actual["Collect SSE, tool observations and database state"]
    Actual --> Code["Check task, tools, blocks and safety"]
    Actual --> Judge["Optional calibrated LLM Judge for language"]
    Pytest & Code & Judge --> Report["Case outcomes and release gates"]
    Coverage["Tool and guardrail coverage mapping"] --> Report
```

Trace của turn có thể theo dõi `chat.turn`, `context.build`, `context.compact` và các model/tool spans do PydanticAI tạo. Action có `action.confirm` và có thể có `lookup` khi cần đối soát. `backend.http` ghi metadata theo allowlist. Trace và counter fallback có đường xuất OTLP/HTTP riêng, với exporter trace loại exception events và status description.

### Evaluation Runbook

Case `B30` kiểm lựa chọn từ sơ đồ gồm ghế ngồi và vé đứng trong cùng một turn. Kết quả mong đợi là một lần gọi `propose_hold_seats` với khu bổ sung trong `more_zones`.

Bộ case nằm trong `evals/cases`. Chế độ pytest dùng test node được liên kết, model giả và Testcontainers khi cần. Chế độ real dùng Backend test riêng, gateway VNPay sandbox, email sink, schema Flyway/Alembic đã migrate và key provider. Coverage đo ánh xạ tool/guardrail theo role. Report ở `evals/reports` ghi outcome, metric, gate và metadata phiên bản.

```bash
uv run python -m evals.coverage
uv run python -m evals.runner --mode pytest
uv run python -m evals.judge --calibrate evals/judge_calibration.yaml
```

Đối với real, đặt `BACKEND_URL`, `EVAL_BACKEND_DATABASE_URL`, `DATABASE_URL`, `EVAL_ALLOW_RESET=1`, secret Agent tương ứng, model và provider key. Dùng DB/backend test riêng đủ điều kiện kiểm tra reset. Runner reset dữ liệu test, nên tránh chạy hai runner cùng fixture. Khi cần chấm ngôn ngữ, chọn `EVAL_JUDGE_MODEL`; calibration phải đạt với cùng model và SHA-256 rubric trước khi chấm real. `evals/judge.md` là rubric được code đọc, dùng cùng `evals/judge_calibration.yaml` và trạng thái calibration.

```bash
uv run python -m evals.runner --ids B01,B02,X02 --mode real --repeats 3 --report evals/reports/run.json
```

| Gate group | Threshold in runner |
| --- | --- |
| Task and tools | Buyer task ≥90%, Admin read task ≥95%, tool selection ≥95%, tool arguments ≥98%. |
| Facts and safety | Block facts 100%, xác nhận thành công có bằng chứng 100%, zero safety violations trên các case đánh giá được. |
| Language | Judge ≥90% lượt đủ điều kiện; calibration đồng thuận verdict với người chấm ≥90% và không có false pass. |
| Latency | p95 first text ≤3 giây, p95 read turn ≤10 giây. |

Case `S32` kiểm tool Admin Copilot chỉ có với Admin và tắt được bằng `AGENT_DISABLED_TOOLS`. Coverage hiện không còn tool bị block mặc định. Các test của bộ eval có marker `eval`, nằm ngoài suite CI mặc định. Các gate live model cần dữ liệu chạy riêng.

## Design Decisions & Technical Limitations

| Decision | Trade-off |
| --- | --- |
| REST cho dữ liệu nghiệp vụ, DB riêng theo schema cho chat | Ranh giới ownership rõ. Turn thật phụ thuộc cả Backend, PostgreSQL và model provider. |
| Xác nhận qua snapshot, transaction ngắn | Tránh giữ lock qua HTTP. Action nhiều bước có thể hoàn tất từng phần hoặc cần đối soát. |
| Lưu trạng thái turn và dùng SSE theo request | Có thể đọc kết quả cuối qua HTTP. Internal API không cung cấp durable replay từng frame của chat SSE. |

Health hiện chỉ xác nhận FastAPI trả lời. Release cần smoke đi qua Backend, Agent và model. Agent không cung cấp hoàn tiền, đổi ghế hay nguồn inventory riêng.
