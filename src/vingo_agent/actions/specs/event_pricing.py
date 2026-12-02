"""Snapshot và thực thi cấu hình giá gộp sau khi admin xác nhận."""

from itertools import batched

import httpx

from vingo_agent.actions.event_progress import after_showtime_or_pricing
from vingo_agent.actions.proposals import BACKEND_OPERATION, Operation
from vingo_agent.actions.registry import OperationSpec, register
from vingo_agent.actions.specs.admin_workflows import read_event
from vingo_agent.schemas.errors import BackendErrorCode
from vingo_agent.tools.base import ToolError
from vingo_agent.tools.catalog import price_tiers, uuid_text, zone_prices


def pricing_snapshot(event):
    status = event.get("status")
    disabled = event.get("disabled_zone_ids", [])
    if status not in {"DRAFT", "PUBLISHED", "CANCELLED"} or not isinstance(disabled, list):
        raise ToolError("INVALID_TOOL_RESULT")
    return {
        "status": status,
        "layout_id": uuid_text(event["seat_layout_id"]) if event.get("seat_layout_id") else None,
        "price_tiers": price_tiers(event),
        "zone_prices": zone_prices(event),
        "disabled_zone_ids": sorted({uuid_text(zone_id) for zone_id in disabled}),
    }


async def check_before(*, backend, payload):
    try:
        event = await read_event(backend, payload["path"]["event_id"])
    except ToolError as error:
        if error.code == "NOT_FOUND":
            return False
        raise
    return pricing_snapshot(event) == payload["before"]


async def execute_pricing(*, backend, payload, idempotency_key):
    path, body = payload["path"], payload["body"]
    result = {"completed_steps": []}

    async def write(operation, data):
        response = await backend.write(operation, path=path, body=data, idempotency_key=idempotency_key)
        if not response.is_success:
            try:
                error = response.json()
            except ValueError:
                error = {}
            code = error.get("code") if isinstance(error, dict) else None
            fallback = "VALIDATION_ERROR" if response.is_client_error else "BACKEND_UNAVAILABLE"
            raise ToolError(
                code if isinstance(code, str) and code in {item.value for item in BackendErrorCode} else fallback
            )

    try:
        for step in payload["steps"]:
            if step == "PRICE_TIERS":
                await write("putPriceTiers", body["price_tiers"])
            elif step == "ZONE_PRICES":
                current = (
                    price_tiers(await read_event(backend, path["event_id"]))
                    if "PRICE_TIERS" in result["completed_steps"]
                    else payload["before"]["price_tiers"]
                )
                by_name = {item["name"]: item["id"] for item in current}
                assignments = []
                for item in body["zone_prices"]:
                    name = item["tier_name"]
                    if name not in by_name:
                        raise ToolError("INVALID_TOOL_RESULT")
                    row = {key: value for key, value in item.items() if key != "tier_name"}
                    assignments.append({**row, "price_tier_id": by_name[name]})
                await write("putZonePrices", assignments)
            elif step == "ZONE_SALES":
                for change in body["zone_sales"]:
                    for batch in batched(change["zone_ids"], 200):
                        await write("updateZoneSales", {**change, "zone_ids": list(batch)})
            result["completed_steps"].append(step)
    except (httpx.RequestError, ToolError) as error:
        code = error.code if isinstance(error, ToolError) else "BACKEND_UNAVAILABLE"
        return "FAILED", code, result
    return "SUCCEEDED", None, result


register(
    Operation.UPDATE_EVENT_PRICING,
    OperationSpec(
        backend_operation=BACKEND_OPERATION[Operation.UPDATE_EVENT_PRICING],
        tool_name="propose_event_pricing",
        role="ADMIN",
        check_before=check_before,
        execute_steps=execute_pricing,
        after_success=after_showtime_or_pricing,
        messages={"SUCCEEDED": "Đã lưu hạng vé và giá."},
    ),
)
