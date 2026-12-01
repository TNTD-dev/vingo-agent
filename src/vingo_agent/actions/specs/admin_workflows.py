"""Luồng xác nhận, snapshot và tra cứu cho KAN-203."""

from functools import partial
from uuid import UUID

from vingo_agent.actions.proposals import BACKEND_OPERATION, Operation
from vingo_agent.actions.registry import LookupMode, OperationSpec, register
from vingo_agent.tools.base import ToolError
from vingo_agent.tools.catalog import as_record, rows, timestamp, uuid_text


async def read_event(backend, event_id):
    return as_record(await backend.read("getAdminEvent", path={"event_id": event_id}), event_id)


async def read_layout(backend, layout_id):
    return as_record(await backend.read("getSeatLayout", path={"layout_id": layout_id}), layout_id)


def layout_zone_map(layout):
    zones = {}
    for item in rows(layout, "zones"):
        zid = uuid_text(item.get("id"))
        code = item.get("code")
        raw_name = item.get("label") if item.get("label") is not None else item.get("name")
        if not isinstance(code, str) or not code.strip():
            raise ToolError("INVALID_TOOL_RESULT")
        if raw_name is not None and not isinstance(raw_name, str):
            raise ToolError("INVALID_TOOL_RESULT")
        zones[zid] = {"code": code.strip(), "name": (raw_name or "").strip() or code.strip()}
    return zones


def zone_sales_snapshot(event, layout, zone_ids):
    status = event.get("status")
    if status not in {"DRAFT", "PUBLISHED", "CANCELLED"}:
        raise ToolError("INVALID_TOOL_RESULT")
    raw_layout_id = event.get("seat_layout_id")
    if not raw_layout_id:
        raise ToolError("VALIDATION_ERROR")
    layout_id = uuid_text(raw_layout_id)
    zones = layout_zone_map(layout)
    for zid in zone_ids:
        if str(zid) not in zones:
            raise ToolError("VALIDATION_ERROR")
    raw_disabled = event.get("disabled_zone_ids")
    if raw_disabled is None:
        disabled_ids = set()
    elif isinstance(raw_disabled, list):
        disabled_ids = {uuid_text(item) for item in raw_disabled}
    else:
        raise ToolError("INVALID_TOOL_RESULT")
    return {
        "status": status,
        "layout_id": layout_id,
        "layout_zone_ids": sorted(zones),
        "disabled_zone_ids": sorted(disabled_ids),
    }


def get_showtime(event, showtime_id):
    for item in rows(event, "showtimes"):
        if item.get("id") == showtime_id:
            return item
    raise ToolError("INVALID_REFERENCE")


def snapshot(operation, event, path):
    if operation == Operation.CANCEL_SHOWTIME:
        show = get_showtime(event, path["showtime_id"])
        return {
            "event_status": event["status"],
            "status": show["status"],
            "starts_at": timestamp(show.get("starts_at")),
        }
    if operation == Operation.CANCEL_EVENT:
        return {
            "status": event["status"],
            "title": event["title"],
            "showtimes": {uuid_text(item["id"]): item["status"] for item in rows(event, "showtimes")},
        }
    if type(event.get("visible")) is not bool:
        raise ToolError("INVALID_TOOL_RESULT")
    return {"status": event["status"], "visible": event["visible"]}


async def current(operation, backend, payload):
    path = payload["path"]
    event = await read_event(
        backend, payload["event_id"] if operation == Operation.CANCEL_SHOWTIME else path["event_id"]
    )
    try:
        return snapshot(operation, event, path)
    except KeyError:
        raise ToolError("INVALID_TOOL_RESULT") from None


async def check_before(operation, *, backend, payload):
    try:
        return await current(operation, backend, payload) == payload.get("before")
    except ToolError as error:
        if error.code in ("NOT_FOUND", "INVALID_REFERENCE"):
            return False
        raise


async def lookup_cancel(operation, *, backend, payload, idempotency_key):
    if (await current(operation, backend, payload))["status"] == "CANCELLED":
        return {}
    return None


async def reconcile_visibility(*, backend, payload):
    value = await current(Operation.UPDATE_EVENT_VISIBILITY, backend, payload)
    if value["status"] == "PUBLISHED" and value["visible"] == payload["body"]["visible"]:
        return {}
    return True if value == payload.get("before") else None


async def current_zone_sales(backend, payload):
    event = await read_event(backend, payload["path"]["event_id"])
    if event.get("status") != "DRAFT" or not event.get("seat_layout_id"):
        return {"status": event.get("status"), "layout_id": event.get("seat_layout_id")}
    layout_id = uuid_text(event["seat_layout_id"])
    if layout_id != (payload.get("before") or {}).get("layout_id"):
        return {"status": "DRAFT", "layout_id": layout_id}
    layout = await read_layout(backend, layout_id)
    return zone_sales_snapshot(event, layout, payload["body"]["zone_ids"])


async def check_before_zone_sales(*, backend, payload):
    try:
        return await current_zone_sales(backend, payload) == payload.get("before")
    except ToolError as error:
        if error.code in ("NOT_FOUND", "INVALID_REFERENCE", "VALIDATION_ERROR"):
            return False
        raise


async def reconcile_zone_sales(*, backend, payload):
    try:
        value = await current_zone_sales(backend, payload)
    except ToolError as error:
        if error.code in ("NOT_FOUND", "INVALID_REFERENCE", "VALIDATION_ERROR"):
            return None
        raise
    before = payload.get("before") or {}
    target_ids = set(payload["body"]["zone_ids"])
    before_disabled = set(before.get("disabled_zone_ids", []))
    expected_disabled = sorted(
        before_disabled - target_ids if payload["body"]["sales_enabled"] else before_disabled | target_ids
    )
    if (
        value.get("status") == "DRAFT"
        and value.get("layout_id") == before.get("layout_id")
        and value.get("layout_zone_ids") == before.get("layout_zone_ids")
        and value.get("disabled_zone_ids") == expected_disabled
        and expected_disabled != sorted(before_disabled)
    ):
        return {}
    return True if value == before else None


def imported_ids(data):
    try:
        return {key: str(UUID(str(data[key]))) for key in ("venue_id", "layout_id")}
    except (ValueError, TypeError):
        raise ValueError("Venue Import thiếu ID hợp lệ") from None


for operation in (Operation.CANCEL_EVENT, Operation.CANCEL_SHOWTIME):
    register(
        operation,
        OperationSpec(
            backend_operation=BACKEND_OPERATION[operation],
            tool_name="propose_" + operation.lower(),
            role="ADMIN",
            check_before=partial(check_before, operation),
            confirm_phrase=lambda payload: payload["confirm_phrase"],
            lookup_mode=LookupMode.READ,
            lookup=partial(lookup_cancel, operation),
        ),
    )

register(
    Operation.UPDATE_EVENT_VISIBILITY,
    OperationSpec(
        backend_operation="updateEventVisibility",
        tool_name="propose_update_event_visibility",
        role="ADMIN",
        check_before=partial(check_before, Operation.UPDATE_EVENT_VISIBILITY),
        lookup_mode=LookupMode.RETRY,
        safe_retry=True,
        reconcile_retry=reconcile_visibility,
    ),
)

register(
    Operation.SEAT_LAYOUT,
    OperationSpec(
        backend_operation="completeVenueImport",
        tool_name="propose_seat_layout",
        role="ADMIN",
        lookup_mode=LookupMode.RETRY,
        safe_retry=True,
        project=imported_ids,
        result_refs={"venue_id": "VENUE", "layout_id": "LAYOUT"},
    ),
)

register(
    Operation.UPDATE_ZONE_SALES,
    OperationSpec(
        backend_operation="updateZoneSales",
        tool_name="propose_update_zone_sales",
        role="ADMIN",
        check_before=check_before_zone_sales,
        lookup_mode=LookupMode.RETRY,
        safe_retry=True,
        reconcile_retry=reconcile_zone_sales,
    ),
)
