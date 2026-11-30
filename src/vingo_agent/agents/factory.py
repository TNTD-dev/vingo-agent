"""Dựng agent theo role và định tuyến model dự phòng."""

import logging
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass, replace
from importlib.resources import files

import httpx
import httpx2
from pydantic_ai import Agent
from pydantic_ai.exceptions import (
    ModelConnectionError,
    ModelHTTPError,
    ModelRateLimitError,
    ModelRequestTimeout,
    ModelServerError,
    ModelUnavailableError,
)
from pydantic_ai.messages import CustomEvent, ModelResponse, PartDeltaEvent, PartStartEvent, TextPart, TextPartDelta
from pydantic_ai.models import CompletedStreamedResponse, StreamedResponse, infer_model
from pydantic_ai.models.fallback import FallbackModel
from pydantic_ai.usage import UsageLimits

from vingo_agent.agents.registry import tools_for
from vingo_agent.guardrails.tool import guarded_tool
from vingo_agent.observability.logging import log_event
from vingo_agent.observability.metrics import record_model_fallback
from vingo_agent.schemas.chat import Role
from vingo_agent.tools.base import TurnDeps


def load_prompt(role: Role) -> str:
    return files("vingo_agent.prompts").joinpath(f"{role.value.lower()}.md").read_text(encoding="utf-8")


def can_fallback(error: Exception, *, mid_stream: bool = False) -> bool:
    if isinstance(error, ModelHTTPError):
        return error.status_code == 429 or error.status_code >= 500
    if mid_stream:
        if isinstance(error, (httpx.HTTPStatusError, httpx2.HTTPStatusError)):
            status = error.response.status_code
            return status == 429 or status >= 500
        # Lỗi trong body có thể đã được SDK phân loại hoặc vẫn là lỗi transport.
        if isinstance(
            error,
            (
                ModelConnectionError,
                ModelRateLimitError,
                ModelRequestTimeout,
                ModelServerError,
                ModelUnavailableError,
                httpx.NetworkError,
                httpx.TimeoutException,
                httpx.RemoteProtocolError,
                httpx2.NetworkError,
                httpx2.TimeoutException,
                httpx2.RemoteProtocolError,
            ),
        ):
            return True
    if isinstance(error.__cause__, Exception):
        return can_fallback(error.__cause__, mid_stream=mid_stream)
    return isinstance(error, (TimeoutError, ConnectionError, httpx.TimeoutException, httpx.NetworkError))


@dataclass
class MidStreamRetry(CustomEvent):
    """Báo orchestrator cắt lại text trước khi mở stream kế tiếp."""


class RetryingStream(StreamedResponse):
    """Đọc sự kiện và response từ cùng một lần gọi model đang hoạt động."""

    def __init__(self, response, events):
        super().__init__(response.model_request_parameters)
        self.active = response
        self.events = events

    def __aiter__(self):
        return self.events

    def _get_event_iterator(self):
        return self.events

    def get(self):
        return self.active.get()

    @property
    def usage(self):
        return self.active.usage

    @property
    def model_name(self):
        return self.active.model_name

    @property
    def provider_name(self):
        return self.active.provider_name

    @property
    def provider_url(self):
        return self.active.provider_url

    @property
    def timestamp(self):
        return self.active.timestamp

    async def close_stream(self):
        await self.active.cancel()

    def time_to_first_chunk(self, request_start):
        return self.active.time_to_first_chunk(request_start)


def text_delta(event):
    if isinstance(event, PartStartEvent) and isinstance(event.part, TextPart):
        return event.part.content
    if isinstance(event, PartDeltaEvent) and isinstance(event.delta, TextPartDelta):
        return event.delta.content_delta
    return ""


class TurnFallbackModel(FallbackModel):
    fallback_used = False
    mid_stream_limits: UsageLimits | None = None

    def _record_fallback(self, model, reason):
        self.fallback_used = True
        log_event(logging.getLogger(__name__), "model.fallback", outcome="FALLBACK", reason=reason)
        record_model_fallback(model.model_id, reason)

    def _record_failed_attempt(self, chain, model, failure, start):
        self._record_fallback(model, "BEFORE_FIRST_TEXT")
        super()._record_failed_attempt(chain, model, failure, start)

    @asynccontextmanager
    async def request_stream(self, messages, model_settings, model_request_parameters, run_context=None):
        async with AsyncExitStack() as stack:

            async def open_attempt(start, retry_usage=None):
                # Đệm metadata/tool để lỗi trước chữ đầu vẫn chuyển model như cũ.
                for index in range(start, len(self.models)):
                    model = self.models[index]
                    try:
                        async with AsyncExitStack() as attempt:
                            response = await attempt.enter_async_context(
                                model.request_stream(messages, model_settings, model_request_parameters, run_context)
                            )
                            iterator = aiter(response)
                            buffered = []
                            async for item in iterator:
                                buffered.append(item)
                                if text_delta(item):
                                    break
                            stack.push_async_exit(attempt.pop_all())
                            return index, response, buffered, iterator
                    except Exception as error:
                        if retry_usage is not None:
                            # Khi lần thử lại lỗi trước chữ đầu, graph không có response để đếm.
                            retry_usage.requests += 1
                        if not can_fallback(error) or index == len(self.models) - 1:
                            raise
                        if retry_usage is not None:
                            self.mid_stream_limits.check_before_request(retry_usage)
                        self._record_fallback(model, "BEFORE_FIRST_TEXT")

            index, response, buffered, iterator = await open_attempt(0)

            async def replay():
                for item in buffered:
                    yield item
                async for item in iterator:
                    yield item

            if self.mid_stream_limits is None or run_context is None:
                response._event_iterator = replay()
                yield response
                return

            async def retry_events():
                nonlocal index, response, buffered, iterator
                while True:
                    try:
                        async for item in replay():
                            yield item
                        return
                    except Exception as error:
                        if (
                            not can_fallback(error, mid_stream=True)
                            or index == len(self.models) - 1
                            or not any(text_delta(item) for item in buffered)
                        ):
                            raise
                        # Graph sẽ đếm response cuối. Kiểm tra chỗ cho nó sau khi tính lần bị đứt.
                        usage = run_context.usage
                        self.mid_stream_limits.check_before_request(replace(usage, requests=usage.requests + 1))
                        usage.requests += 1
                        await stack.aclose()
                        stream.active = CompletedStreamedResponse(
                            ModelResponse(parts=[]), model_request_parameters=model_request_parameters
                        )
                        self._record_fallback(self.models[index], "MID_STREAM")
                        yield MidStreamRetry()
                        index, response, buffered, iterator = await open_attempt(index + 1, retry_usage=usage)
                        stream.active = response

            events = retry_events()
            stream = RetryingStream(response, events)
            try:
                yield stream
            finally:
                await events.aclose()


def build_model(primary, fallback=""):
    primary = infer_model(primary) if isinstance(primary, str) else primary
    return TurnFallbackModel(primary, fallback, fallback_on=can_fallback) if fallback else primary


def build_agent(role: Role, *, model, disabled_tools: frozenset[str]):
    return Agent(
        model,
        deps_type=TurnDeps,
        output_type=str,
        instructions=load_prompt(role),
        tools=[guarded_tool(name, fn) for name, fn in tools_for(role, disabled_tools).items()],
    )
