"""Mở bước tiếp theo sau khi thao tác sự kiện đã thành công."""

from datetime import UTC, datetime
from uuid import UUID

from vingo_agent.actions.proposals import DEFAULT_TTL, Operation
from vingo_agent.config import get_settings
from vingo_agent.tools.base import ToolError
from vingo_agent.tools.event_checks import publish_checks
from vingo_agent.tools.proposals import create_admin_card, publish_display


async def after_create_event(*, backend, result, **kwargs):
    from vingo_agent.tools.event_workflows import build_showtime_form

    if not get_settings().agent_admin_workflows_enabled or "event_id" not in result:
        return None
    form = await build_showtime_form(backend, UUID(result["event_id"]))
    return [form], [{"level": "INFO", "text": "Bước 2/4: thêm suất diễn"}]


async def after_showtime_or_pricing(*, backend, conversation_id, context, **kwargs):
    from vingo_agent.tools.event_workflows import build_pricing_form

    settings = get_settings()
    if not settings.agent_admin_workflows_enabled:
        return None
    action, _ = context
    path = action["payload"]["path"]
    event_id = path["event_id"]
    try:
        check = await publish_checks(backend, event_id)
    except ToolError as error:
        if error.code == "EVENT_LOCKED":
            return None
        raise

    failed = {item.key for item in check.checks if item.state == "FAIL"}
    if action["operation"] == Operation.CREATE_SHOWTIME and "PRICES" in failed:
        return [await build_pricing_form(backend, UUID(event_id), conversation_id=conversation_id)], []
    if failed:
        return [check], []
    if "propose_publish_event" in settings.agent_disabled_tools:
        return None
    card = await create_admin_card(
        conversation_id=conversation_id,
        actor_id=action["actor_id"],
        turn_id=None,
        operation=Operation.PUBLISH_EVENT,
        payload={"path": {"event_id": event_id}, "body": None},
        display=publish_display(check),
        expires_at=datetime.now(UTC) + DEFAULT_TTL,
    )
    return [card], []
