"""Vòng turn chỉ đọc: lease trước SSE, transaction ngắn, dọn dẹp kể cả khi ngắt."""

import asyncio
import hashlib
import json
import logging
import time
from contextlib import aclosing
from dataclasses import replace
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from pydantic_ai import Agent
from pydantic_ai.exceptions import UsageLimitExceeded
from pydantic_ai.messages import (
    FunctionToolCallEvent,
    FunctionToolResultEvent,
    ModelRequest,
    ModelResponse,
    PartStartEvent,
    ToolCallPart,
    UserPromptPart,
)
from pydantic_ai.usage import RunUsage

from vingo_agent.agents.factory import (
    MidStreamRetry,
    TurnFallbackModel,
    build_agent,
    build_model,
    load_prompt,
    text_delta,
)
from vingo_agent.api.sse import EventType, StreamEvent
from vingo_agent.clients.backend import BackendClient
from vingo_agent.config import get_settings
from vingo_agent.context.builder import build_context, open_form_context
from vingo_agent.context.compaction import compact_if_needed
from vingo_agent.context.tokens import TokenEstimator, text_chars
from vingo_agent.guardrails.input import InputRejected, check_input, redact
from vingo_agent.guardrails.limits import usage_limits
from vingo_agent.guardrails.output import WARNING_TYPES, Evidence, check_reply, revenue_amounts
from vingo_agent.observability.logging import denied, log_event
from vingo_agent.observability.tracing import set_content, span
from vingo_agent.persistence import repositories as repo
from vingo_agent.schemas.blocks import PublishCheck, SeatMap, VenueImportPreview
from vingo_agent.tools.base import ToolError, TurnDeps
from vingo_agent.tools.blocks import build_block

logger = logging.getLogger(__name__)


async def authorize(conversation_id, principal):
    conversation = await repo.get_conversation(conversation_id)
    if not conversation or conversation["owner_id"] != principal.user_id:
        denied("NOT_FOUND")
        raise HTTPException(404, "NOT_FOUND")
    if conversation["role"] != principal.role:
        denied("FORBIDDEN")
        raise HTTPException(403, "FORBIDDEN")
    return conversation


def filtered(value):
    # Kết quả tool đã qua projection; thêm lớp che bí mật trước khi lưu lịch sử.
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, dict):
        return {
            k: filtered(v)
            for k, v in value.items()
            if k.lower() not in {"qr_token", "payment_url", "email", "phone", "token"}
        }
    if isinstance(value, list):
        return [filtered(v) for v in value]
    return value


def amounts_in(value):
    amounts = set()
    if isinstance(value, dict):
        amounts.update(revenue_amounts(value))
        for key, item in value.items():
            if (
                key in {"price", "price_from", "amount", "total", "subtotal", "total_amount", "unit_price"}
                and type(item) is int
            ):
                amounts.add(item)
            amounts.update(amounts_in(item))
    elif isinstance(value, list):
        for item in value:
            amounts.update(amounts_in(item))
    return amounts


def progress_step(name: str) -> str:
    """Nhóm tool theo việc đang làm, cho frame progress."""
    if name.startswith("propose_"):
        return "PROPOSING"
    if name in {"confirm_pending_action", "reject_pending_action"}:
        return "EXECUTING"
    if name.startswith("search"):
        return "SEARCHING"
    return "READING"


async def run_turn(*, conversation_id, request, principal):
    """Chuẩn bị trước stream rồi trả async iterator; lỗi HTTP vẫn trả JSON được."""
    settings = get_settings()
    deadline = time.monotonic() + settings.turn_deadline_s
    await authorize(conversation_id, principal)
    # Hash không lưu bản thô, nhưng vẫn phân biệt hai command có bí mật khác nhau.
    command_hash = hashlib.sha256(request.model_dump_json().encode()).hexdigest()
    try:
        turn = await repo.create_turn(conversation_id, request.command_id, command_hash)
    except ValueError as exc:
        # Backend chỉ map mã có trong ErrorCode của nó; trùng command_id khác nội dung = IDEMPOTENCY_CONFLICT.
        denied("IDEMPOTENCY_CONFLICT")
        raise HTTPException(409, "IDEMPOTENCY_CONFLICT") from exc
    turn_id = turn["id"]
    if turn["state"] != "RUNNING":

        async def replay():
            final = turn["final_text_and_blocks"] or {}
            seq = 0
            for event_type, payload in [
                ("turn.started", {"turn_id": str(turn_id)}),
                ("text.delta", {"text": final.get("text", "")}),
                *[("block", block) for block in final.get("blocks", [])],
                *[("notice", notice) for notice in final.get("notices", [])],
                ("turn.failed", {"code": final.get("code", "BACKEND_UNAVAILABLE")})
                if turn["state"] == "FAILED"
                else ("turn.completed", {"status": turn["state"]}),
            ]:
                seq += 1
                yield StreamEvent(turn_id=turn_id, seq=seq, type=event_type, payload=payload)

        return replay()
    if not turn.get("_created", True):
        # Turn cùng command_id đang chạy thật (còn giữ lease) → 409. Mất lease (stream chưa từng chạy,
        # process chết) → đóng FAILED để lần gửi lại nhận kết quả thay vì 409 mãi.
        conversation = await repo.get_conversation(conversation_id)
        alive = (
            conversation["active_turn_id"] == turn_id
            and conversation["active_until"] is not None
            and conversation["active_until"] > datetime.now(UTC)
        )
        if alive:
            denied("TURN_IN_PROGRESS")
            raise HTTPException(409, "TURN_IN_PROGRESS")
        await repo.transition_turn(turn_id, "RUNNING", "FAILED", final_text_and_blocks={"code": "BACKEND_UNAVAILABLE"})
        await repo.release_turn(conversation_id, turn_id)
        return await run_turn(conversation_id=conversation_id, request=request, principal=principal)
    if not await repo.acquire_turn(conversation_id, turn_id, settings.lease_s):
        await repo.discard_unstarted_turn(turn_id)
        denied("TURN_IN_PROGRESS")
        raise HTTPException(409, "TURN_IN_PROGRESS")
    try:
        text = redact(check_input(request.text, max_chars=settings.max_input_chars))
    except InputRejected as exc:
        try:
            await repo.transition_turn(turn_id, "RUNNING", "FAILED", final_text_and_blocks={"code": exc.code})
        finally:
            await repo.release_turn(conversation_id, turn_id)
        raise HTTPException(exc.status_code, exc.code) from exc
    # Xóa tham chiếu tới input thô trước khi tạo iterator sống qua toàn bộ stream.
    selection, visible_action, upload_ids = request.selection, request.visible_action, request.upload_ids
    drafts = {
        "venue_draft": request.venue_draft,
        "event_draft": request.event_draft,
        "showtime_draft": request.showtime_draft,
        "pricing_draft": request.pricing_draft,
    }
    draft_kind = next((field.removesuffix("_draft") for field, draft in drafts.items() if draft is not None), None)
    draft_context = {
        "venue": "Admin đã điền form tạo sân mới.",
        "event": "Admin đã gửi form tạo sự kiện. Gọi propose_create_event không tham số.",
        "showtime": "Admin đã gửi form tạo suất. Gọi propose_create_showtime không tham số.",
        "pricing": "Admin đã gửi form cấu hình giá sự kiện. Gọi propose_event_pricing với event_id.",
    }.get(draft_kind)
    del request

    async def stream():
        started = time.monotonic()
        with span(
            "chat.turn", kind="CHAIN", turn_id=str(turn_id), role=principal.role, **{"session.id": str(conversation_id)}
        ) as trace:
            if draft_kind is not None:
                trace.set_attribute("chat.form_draft", draft_kind)
            set_content(trace, input=text)
            seq, final_text, state, code = 0, "", "FAILED", "BACKEND_UNAVAILABLE"
            usage = RunUsage()
            model = None
            mid_stream_retry = False
            try:
                user_content = {"text": text}
                if upload_ids:
                    user_content["upload_ids"] = [str(value) for value in upload_ids]
                blocks, messages, amounts = {}, [{"kind": "USER", "content": user_content}], set()
                notices = []
                succeeded = set()
                announced = {}  # tên tool -> số lần đã báo progress sớm
                model_version = None
                last_input_tokens = last_input_chars = None

                def event(kind, payload):
                    nonlocal seq
                    seq += 1
                    return StreamEvent(turn_id=turn_id, seq=seq, type=kind, payload=payload)

                async def persist():
                    await repo.append_messages(conversation_id, turn_id, messages)
                    if model_version:
                        await repo.set_model_version(turn_id, model_version)
                    if last_input_tokens is not None:
                        await repo.set_input_usage(turn_id, last_input_tokens, last_input_chars)
                    await repo.transition_turn(
                        turn_id,
                        "RUNNING",
                        state,
                        final_text_and_blocks={
                            "text": final_text,
                            "blocks": list(blocks.values()),
                            "notices": notices,
                            **({"submitted_form": draft_kind} if draft_kind else {}),
                            **({"code": code} if state == "FAILED" else {}),
                        },
                    )

                try:
                    yield event("turn.started", {"turn_id": str(turn_id)})
                    timeout = asyncio.timeout_at(deadline)
                    async with timeout:
                        model = build_model(settings.agent_model, settings.agent_fallback_model)
                        agent = build_agent(principal.role, model=model, disabled_tools=settings.agent_disabled_tools)
                        limits = usage_limits(settings)
                        if isinstance(model, TurnFallbackModel):
                            model.mid_stream_limits = limits
                        pending = await repo.get_pending_action(conversation_id)
                        prompt = load_prompt(principal.role)
                        now = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).isoformat()
                        open_form = None
                        if principal.role == "ADMIN" and settings.agent_admin_workflows_enabled and draft_kind is None:
                            open_form = open_form_context(await repo.latest_turn_blocks(conversation_id))

                        tool_schema_size = text_chars(
                            json.dumps(
                                [
                                    {
                                        "name": name,
                                        "description": tool.description,
                                        "parameters": tool.function_schema.json_schema,
                                    }
                                    for name, tool in agent._function_toolset.tools.items()
                                ],
                                ensure_ascii=False,
                            )
                        )

                        estimator = TokenEstimator(settings.default_chars_per_token)
                        previous_usage = await repo.get_last_input_usage(conversation_id)
                        if previous_usage:
                            estimator.observe(
                                previous_usage["last_input_tokens"],
                                previous_usage["last_input_chars"],
                                tool_schema_size,
                            )
                            estimator.reset_anchor()

                        async def context():
                            with span("context.build", kind="CHAIN") as context_trace:
                                messages = await build_context(
                                    conversation_id,
                                    now_vn=now,
                                    pending_action=pending,
                                    open_form=open_form,
                                    new_message=text,
                                    trace=context_trace,
                                )
                                if draft_context is not None:
                                    messages = [
                                        *messages,
                                        ModelRequest(parts=[UserPromptPart(draft_context)]),
                                    ]
                                tokens = estimator.estimate(text_chars(messages) + len(prompt), tool_schema_size)
                                context_trace.set_attribute("context_tokens_est", tokens)
                                return messages, tokens

                        async def estimate_after_compact():
                            estimator.reset_anchor()
                            _, tokens = await context()
                            return tokens

                        async def compact(tokens_before, estimate_after, compact_trace):
                            compact_trace.set_attribute("context_tokens_est", tokens_before)
                            compact_trace.set_attribute("tokens_before", tokens_before)
                            compact_trace.set_attribute("tokens_after", tokens_before)
                            compact_trace.set_attribute("compacted", False)

                            async def measure_after():
                                compact_trace.set_attribute("compacted", True)
                                tokens_after = await estimate_after()
                                compact_trace.set_attribute("tokens_after", tokens_after)
                                return tokens_after

                            await compact_if_needed(
                                conversation_id, tokens_before, summarize=summarize, estimate=measure_after
                            )

                        async def summarize(instructions, summary, rows):
                            summarizer = Agent(model, instructions=instructions)
                            result = await summarizer.run(
                                json.dumps(
                                    {"summary": summary, "messages": [dict(row) for row in rows]},
                                    default=str,
                                    ensure_ascii=False,
                                ),
                                usage=usage,
                                usage_limits=limits,
                                conversation_id=str(conversation_id),
                            )
                            return redact(result.output)

                        with span("context.compact", kind="CHAIN") as compact_trace:
                            _, tokens_before = await context()
                            await compact(tokens_before, estimate_after_compact, compact_trace)
                        history, _ = await context()
                        if upload_ids:
                            history.append(
                                ModelRequest(
                                    parts=[
                                        UserPromptPart(json.dumps({"upload_ids": [str(value) for value in upload_ids]}))
                                    ]
                                )
                            )
                        if selection:
                            kind = "SEAT" if selection.type.value == "SEATS" else selection.type.value
                            valid = [
                                str(value)
                                for value in selection.ids
                                if await repo.has_ref(conversation_id, kind, value)
                            ]
                            if len(valid) != len(selection.ids):
                                yield event(
                                    "notice", {"level": "WARN", "text": "Lựa chọn không hợp lệ đã được bỏ qua."}
                                )
                            if valid:
                                history.append(
                                    ModelRequest(parts=[UserPromptPart(json.dumps({"selection": valid, "type": kind}))])
                                )
                        async with aclosing(BackendClient(settings, principal.agent_token)) as backend:
                            deps = TurnDeps(
                                principal,
                                conversation_id,
                                turn_id,
                                backend,
                                visible_action=visible_action,
                                message_upload_ids=tuple(upload_ids),
                                **drafts,
                            )
                            history_count = len(history)
                            async with agent.iter(
                                message_history=history,
                                deps=deps,
                                usage=usage,
                                usage_limits=limits,
                                conversation_id=str(conversation_id),
                            ) as run:
                                async for node in run:
                                    if Agent.is_model_request_node(node):
                                        request_messages = [
                                            *run.ctx.state.message_history,
                                            replace(node.request, instructions=prompt),
                                        ]
                                        tokens_before = estimator.estimate(
                                            text_chars(request_messages), tool_schema_size
                                        )
                                        if tokens_before >= (
                                            settings.compact_ratio
                                            * (settings.context_window_tokens - settings.output_reserved_tokens)
                                        ):
                                            current = run.ctx.state.message_history[history_count:]

                                            async def estimate_current(current=current, node=node):
                                                # Callback chỉ chạy sau khi summary đã thay history trong DB.
                                                estimator.reset_anchor()
                                                history, _ = await context()
                                                return estimator.estimate(
                                                    text_chars(
                                                        [
                                                            *history,
                                                            *current,
                                                            replace(node.request, instructions=prompt),
                                                        ]
                                                    ),
                                                    tool_schema_size,
                                                )

                                            with span("context.compact", kind="CHAIN") as compact_trace:
                                                await compact(tokens_before, estimate_current, compact_trace)
                                            compacted_history, _ = await context()
                                            history_count = len(compacted_history)
                                            run.ctx.state.message_history[:] = [*compacted_history, *current]
                                        keep_chars = len(final_text)
                                        async with node.stream(run.ctx) as response:
                                            # node.stream đã thêm request; history chưa có response.
                                            request_chars = text_chars(run.ctx.state.message_history)
                                            async for item in response:
                                                if isinstance(item, MidStreamRetry):
                                                    mid_stream_retry = True
                                                    final_text = final_text[:keep_chars]
                                                    yield event(
                                                        EventType.TEXT_RESET,
                                                        {"keep_chars": keep_chars, "reason": "MODEL_RETRY"},
                                                    )
                                                    continue
                                                if isinstance(item, PartStartEvent) and isinstance(
                                                    item.part, ToolCallPart
                                                ):
                                                    # Báo tool ngay khi model bắt đầu gọi, trước khi tool chạy.
                                                    tool_name = item.part.tool_name
                                                    announced[tool_name] = announced.get(tool_name, 0) + 1
                                                    yield event(
                                                        "progress",
                                                        {"step": progress_step(tool_name), "tool": tool_name},
                                                    )
                                                delta = text_delta(item)
                                                if delta:
                                                    model_version = response.response.model_name or model_version
                                                    final_text += delta
                                                    yield event("text.delta", {"text": delta})
                                        input_tokens = response.response.usage.input_tokens
                                        if estimator.observe(input_tokens, request_chars, tool_schema_size):
                                            last_input_tokens, last_input_chars = input_tokens, request_chars
                                    elif Agent.is_call_tools_node(node):
                                        async with node.stream(run.ctx) as tool_stream:
                                            async for item in tool_stream:
                                                if isinstance(item, FunctionToolCallEvent):
                                                    name = item.part.tool_name
                                                    if announced.get(name, 0) > 0:
                                                        announced[name] -= 1
                                                    else:
                                                        yield event(
                                                            "progress", {"step": progress_step(name), "tool": name}
                                                        )
                                                    messages.append(
                                                        {
                                                            "kind": "TOOL_CALL",
                                                            "content": filtered(
                                                                {
                                                                    "tool_name": name,
                                                                    "tool_call_id": item.part.tool_call_id,
                                                                    "args": item.part.args_as_dict(),
                                                                }
                                                            ),
                                                        }
                                                    )
                                                elif isinstance(item, FunctionToolResultEvent):
                                                    result = filtered(item.part.content)
                                                    if (
                                                        principal.role == "BUYER"
                                                        and isinstance(result, dict)
                                                        and result.get("ok")
                                                    ):
                                                        for block in deps.blocks:
                                                            if isinstance(block, SeatMap):
                                                                # ID của sơ đồ vừa dựng.
                                                                result["meta"]["current_seat_map"] = {
                                                                    "showtime_id": str(block.showtime_id),
                                                                    "zone_id": str(block.zone_id)
                                                                    if block.zone_id
                                                                    else None,
                                                                }
                                                    item.part.content = result
                                                    messages.append(
                                                        {
                                                            "kind": "TOOL_RESULT",
                                                            "content": {
                                                                "tool_name": item.part.tool_name,
                                                                "tool_call_id": item.part.tool_call_id,
                                                                "result": result,
                                                            },
                                                        }
                                                    )
                                                    if isinstance(result, dict) and result.get("ok") is True:
                                                        amounts.update(amounts_in(result))
                                                    # Tool Buyer và tool đọc Admin tự thêm block; chỉ dựng khi chưa có.
                                                    if (
                                                        principal.role != "BUYER"
                                                        and not deps.blocks
                                                        and isinstance(result, dict)
                                                        and result.get("ok")
                                                    ):
                                                        block = build_block(
                                                            result.get("meta", {}).get("operation"),
                                                            result["data"],
                                                            role=principal.role,
                                                        )
                                                        if block:
                                                            deps.blocks.append(block)
                                                    if not isinstance(result, dict) or result.get("ok") is not True:
                                                        # Kết quả preview vẫn có ích khi tool không tạo được đề xuất.
                                                        deps.blocks[:] = [
                                                            block
                                                            for block in deps.blocks
                                                            if isinstance(block, (VenueImportPreview, PublishCheck))
                                                        ]
                                                    for block in deps.blocks:
                                                        data = block.model_dump(mode="json")
                                                        if (
                                                            principal.role == "BUYER"
                                                            and item.part.tool_name == "confirm_pending_action"
                                                        ):
                                                            amounts.update(amounts_in(data))
                                                            if (
                                                                data["type"] == "ActionResult"
                                                                and data["status"] == "SUCCEEDED"
                                                                and data["operation"] in {"HOLD_SEATS", "CANCEL_ORDER"}
                                                            ):
                                                                succeeded.add(data["operation"])
                                                        payload = {"type": data.pop("type"), "payload": data}
                                                        blocks[payload["type"]] = payload
                                                        if principal.role != "BUYER" or payload["type"] != "SeatMap":
                                                            yield event("block", payload)
                                                    deps.blocks.clear()
                                                    for notice in deps.notices:
                                                        notices.append(notice)
                                                        yield event("notice", notice)
                                                    deps.notices.clear()
                                if run.result:
                                    responses = [m for m in run.result.new_messages() if isinstance(m, ModelResponse)]
                                    if responses:
                                        model_version = responses[-1].model_name
                        with span("response.check", kind="GUARDRAIL") as check_trace:
                            _, context_rows = await repo.load_context(conversation_id)
                            for row in context_rows:
                                if row["kind"] == "TOOL_RESULT":
                                    result = row["content"].get("result")
                                    if isinstance(result, dict) and result.get("ok") is True:
                                        amounts.update(amounts_in(result))
                            warnings = check_reply(
                                final_text, Evidence(frozenset(succeeded), frozenset(amounts), user_text=text)
                            )
                            check_trace.set_attribute("warnings", len(warnings))
                            check_trace.set_attribute("warning_types", [WARNING_TYPES[warning] for warning in warnings])
                        for warning in warnings:
                            denied("UNVERIFIED_REPLY")
                            notice = {"level": "WARN", "text": warning}
                            notices.append(notice)
                            yield event("notice", notice)
                        state = (
                            "AWAITING_CONFIRMATION" if await repo.get_pending_action(conversation_id) else "COMPLETED"
                        )
                except UsageLimitExceeded:
                    denied("LIMIT_EXCEEDED")
                    code = "LIMIT_EXCEEDED"
                except TimeoutError:
                    code = "LIMIT_EXCEEDED" if timeout.expired() else "BACKEND_UNAVAILABLE"
                    denied(code)
                except ToolError as exc:
                    code = exc.code
                except Exception as exc:
                    code = "BACKEND_UNAVAILABLE"
                    # Không nuốt lỗi lạ: ghi loại lỗi (không ghi nội dung) để còn điều tra.
                    log_event(
                        logger, "turn.error", turn_id=str(turn_id), outcome="FAILED", error_code=type(exc).__name__
                    )
                finally:
                    if principal.role == "BUYER":
                        # Xếp SeatMap cuối để thứ tự phát trực tiếp và phát lại trùng nhau.
                        seatmap = blocks.pop("SeatMap", None)
                        confirm = blocks.get("ConfirmAction")
                        if seatmap and (not confirm or confirm["payload"]["operation"] != "HOLD_SEATS"):
                            blocks["SeatMap"] = seatmap
                    final_text = redact(final_text)
                    set_content(trace, output=final_text)
                    if final_text:
                        messages.append({"kind": "ASSISTANT", "content": {"text": redact(final_text)}})

                    async def finish():
                        try:
                            await persist()
                        finally:
                            await repo.release_turn(conversation_id, turn_id)

                    task = asyncio.create_task(finish())
                    try:
                        await asyncio.shield(task)
                    except asyncio.CancelledError:
                        await task
                        raise
                    except Exception:
                        state, code = "FAILED", "BACKEND_UNAVAILABLE"
                if principal.role == "BUYER" and "SeatMap" in blocks:
                    yield event("block", blocks["SeatMap"])
                yield (
                    event("turn.completed", {"status": state})
                    if state != "FAILED"
                    else event("turn.failed", {"code": code})
                )
            finally:
                trace.set_attribute("outcome", state)
                trace.set_attribute("tool_calls", usage.tool_calls)
                trace.set_attribute("model_calls", usage.requests)
                trace.set_attribute("mid_stream_retry", mid_stream_retry)
                trace.set_attribute("fallback_used", isinstance(model, TurnFallbackModel) and model.fallback_used)
                log_event(
                    logger,
                    "turn.completed",
                    turn_id=str(turn_id),
                    role=principal.role,
                    outcome=state,
                    duration_ms=(time.monotonic() - started) * 1000,
                )

    return stream()
