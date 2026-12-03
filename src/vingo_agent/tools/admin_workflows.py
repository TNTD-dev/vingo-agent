"""Huỷ, ẩn/hiện và nhập sơ đồ qua đề xuất Admin."""

from datetime import UTC, datetime, timedelta, timezone
from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

try:
    VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
except ZoneInfoNotFoundError:
    VN_TZ = timezone(timedelta(hours=7), "Asia/Ho_Chi_Minh")

from pydantic import Field
from pydantic_ai import RunContext

from vingo_agent.actions.proposals import Operation
from vingo_agent.actions.specs.admin_workflows import (
    get_showtime,
    layout_zone_map,
    read_event,
    read_layout,
    snapshot,
    zone_sales_snapshot,
)
from vingo_agent.persistence.uploads import get_uploads
from vingo_agent.schemas.chat import LayoutType, Role, VenueCity, VenueName
from vingo_agent.tools.base import ToolError, TurnDeps, ok, require_ref
from vingo_agent.tools.blocks import build_venue_import_preview
from vingo_agent.tools.catalog import as_record, rows, timestamp, uuid_text
from vingo_agent.tools.proposals import _admin_proposal

Reason = Annotated[str, Field(min_length=3, max_length=500)]
LayoutName = Annotated[str, Field(min_length=1, max_length=200)]
ZoneIdList = Annotated[list[UUID], Field(min_length=1, max_length=200)]


def _required(value, *, minimum=1):
    if value is None or len(value.strip()) < minimum:
        raise ToolError("INVALID_ARGUMENT")
    return value.strip()


def _row(label, value):
    return {"label": label, "value": str(value)}


@_admin_proposal(Operation.CANCEL_EVENT)
async def propose_cancel_event(ctx: RunContext[TurnDeps], event_id: UUID, reason: Reason) -> dict:
    """Đề xuất huỷ sự kiện chưa mở bán. Admin gõ lại tên sự kiện trên thẻ. → cancelEvent"""
    reason = _required(reason, minimum=3)
    await require_ref(ctx.deps, "EVENT", event_id)
    path = {"event_id": str(event_id)}
    event = await read_event(ctx.deps.backend, path["event_id"])
    before = snapshot(Operation.CANCEL_EVENT, event, path)
    active = [status for status in before["showtimes"].values() if status != "CANCELLED"]
    if before["status"] not in {"DRAFT", "PUBLISHED"} or any(status not in {"DRAFT", "SCHEDULED"} for status in active):
        raise ToolError("EVENT_LOCKED")
    phrase = _required(before["title"])
    display = {
        "confirm_phrase": phrase,
        "rows": [_row("Sự kiện sẽ huỷ", phrase), _row("Số suất ảnh hưởng", len(active)), _row("Lý do", reason)],
    }
    return path, {"reason": reason}, display, {"before": before, "confirm_phrase": phrase}


@_admin_proposal(Operation.CANCEL_SHOWTIME)
async def propose_cancel_showtime(ctx: RunContext[TurnDeps], event_id: UUID, showtime_id: UUID, reason: Reason) -> dict:
    """Đề xuất huỷ suất chưa mở bán. Admin gõ lại giờ suất trên thẻ. → cancelShowtime"""
    reason = _required(reason, minimum=3)
    await require_ref(ctx.deps, "EVENT", event_id)
    await require_ref(ctx.deps, "SHOWTIME", showtime_id)
    path = {"showtime_id": str(showtime_id)}
    event = await read_event(ctx.deps.backend, str(event_id))
    show = get_showtime(event, path["showtime_id"])
    if event.get("status") not in {"DRAFT", "PUBLISHED"} or show.get("status") not in {"DRAFT", "SCHEDULED"}:
        raise ToolError("SHOWTIME_LOCKED")
    if (
        event["status"] == "PUBLISHED"
        and sum(item.get("status") != "CANCELLED" for item in rows(event, "showtimes")) <= 1
    ):
        raise ToolError("SHOWTIME_LOCKED")
    before = snapshot(Operation.CANCEL_SHOWTIME, event, path)
    local_time = datetime.fromisoformat(timestamp(show.get("starts_at"))).astimezone(VN_TZ)
    phrase = local_time.strftime("%H:%M %d/%m/%Y")
    display = {
        "confirm_phrase": phrase,
        "rows": [_row("Sự kiện", event["title"]), _row("Suất sẽ huỷ", phrase), _row("Lý do", reason)],
    }
    return path, {"reason": reason}, display, {"before": before, "confirm_phrase": phrase, "event_id": str(event_id)}


@_admin_proposal(Operation.UPDATE_EVENT_VISIBILITY)
async def propose_update_event_visibility(
    ctx: RunContext[TurnDeps], event_id: UUID, visible: bool, reason: Reason
) -> dict:
    """Đề xuất ẩn hoặc hiển thị sự kiện đã công bố. → updateEventVisibility"""
    reason = _required(reason, minimum=3)
    await require_ref(ctx.deps, "EVENT", event_id)
    path = {"event_id": str(event_id)}
    event = await read_event(ctx.deps.backend, path["event_id"])
    if event.get("status") != "PUBLISHED":
        raise ToolError("EVENT_LOCKED")
    before = snapshot(Operation.UPDATE_EVENT_VISIBILITY, event, path)
    label = {True: "Công khai", False: "Đã ẩn"}
    display = {
        "rows": [
            _row("Sự kiện", event["title"]),
            _row("Hiển thị", f"{label[before['visible']]} → {label[visible]}"),
            _row("Lý do", reason),
        ]
    }
    return path, {"visible": visible, "reason": reason}, display, {"before": before}


def _revision(session, session_id):
    value = as_record(session, session_id).get("revision")
    if type(value) is not int or value < 0 or session.get("status") != "DRAFT":
        raise ToolError("INVALID_TOOL_RESULT")
    return value


async def start_new_venue(
    ctx: RunContext[TurnDeps],
    name: VenueName | None = None,
    city: VenueCity | None = None,
    layout_name: VenueName | None = None,
    layout_type: LayoutType | None = None,
    upload_ids: Annotated[list[UUID], Field(max_length=4)] | None = None,
) -> dict:
    """Mở form khi admin muốn tạo sân chưa có trong list_venues. Chỉ điền thông tin đã biết, không tự bịa địa chỉ.
    → start_new_venue (local)
    """
    deps = ctx.deps
    if deps.principal.role != Role.ADMIN:
        raise ToolError("FORBIDDEN")
    for upload_id in upload_ids or []:
        await require_ref(deps, "UPLOAD", upload_id)
    prefill = {"name": name, "city": city, "layout_name": layout_name, "layout_type": layout_type}
    return ok(
        "start_new_venue",
        {
            "prefill": {key: value for key, value in prefill.items() if value is not None},
            "upload_ids": [str(upload_id) for upload_id in upload_ids or []],
        },
        observed_at=datetime.now(UTC),
    )


@_admin_proposal(Operation.SEAT_LAYOUT)
async def propose_seat_layout(
    ctx: RunContext[TurnDeps],
    upload_ids: Annotated[list[UUID], Field(min_length=1, max_length=4)],
    layout_name: LayoutName | None = None,
    layout_type: LayoutType | None = None,
    venue_id: UUID | None = None,
    overview_id: UUID | None = None,
    venue_name: LayoutName | None = None,
    address: Annotated[str, Field(max_length=500)] | None = None,
    city: Annotated[str, Field(max_length=100)] | None = None,
    district: Annotated[str, Field(max_length=100)] | None = None,
) -> dict:
    """Xem trước SVG đính kèm, rồi đề xuất lưu sơ đồ. Dùng upload_ids theo thứ tự đính kèm.
    Khi admin đã điền form, code dùng dữ liệu từ form. Sân mới chưa điền form cần tên, địa chỉ và thành phố.
    → completeVenueImport
    """
    deps = ctx.deps
    if len(set(upload_ids)) != len(upload_ids) or (overview_id is not None and venue_id is None):
        raise ToolError("INVALID_ARGUMENT")
    venue_draft = deps.venue_draft if venue_id is None else None
    if venue_draft is not None and deps.message_upload_ids:
        if set(upload_ids) != set(deps.message_upload_ids):
            raise ToolError("INVALID_REFERENCE")
        upload_ids = list(deps.message_upload_ids)
    if (
        venue_draft is not None
        and venue_draft.seat_map_types
        and len(venue_draft.seat_map_types) != len(upload_ids) - 1
    ):
        raise ToolError("INVALID_ARGUMENT")
    minimum_files = 1 if overview_id is not None else 2
    if len(upload_ids) < minimum_files:
        raise ToolError("INVALID_ARGUMENT")
    # Kiểm tra ID có nguồn trước, rồi mới kiểm tham số sơ đồ và sân.
    create = {}
    if venue_id is not None:
        await require_ref(deps, "VENUE", venue_id)
        create["target_venue_id"] = str(venue_id)
    if overview_id is not None:
        await require_ref(deps, "OVERVIEW", overview_id)
        create["overview_id"] = str(overview_id)
    for upload_id in upload_ids:
        await require_ref(deps, "UPLOAD", upload_id)
    uploads = await get_uploads(deps.principal.user_id, upload_ids, with_content=True)
    if set(uploads) != set(upload_ids):
        raise ToolError("INVALID_REFERENCE")

    if venue_draft is not None:
        layout_name, layout_type = venue_draft.layout_name, venue_draft.layout_type
    else:
        layout_name = _required(layout_name)
        if layout_type is None:
            raise ToolError("INVALID_ARGUMENT")
    draft = {"layout_name": layout_name, "layout_type": layout_type}
    if venue_id is None:
        if venue_draft is not None:
            draft["venue"] = venue_draft.model_dump(
                exclude={"layout_name", "layout_type", "seat_map_types"}, exclude_none=True
            )
        else:
            draft["venue"] = {"name": _required(venue_name), "address": _required(address), "city": _required(city)}
            if district is not None:
                draft["venue"]["district"] = district
        venue = draft["venue"]

    backend = deps.backend
    if venue_id is not None:
        venue = as_record(await backend.read("getAdminVenue", path={"venue_id": str(venue_id)}), str(venue_id))
    session = await backend.stage_import("createVenueImport", body=create)
    session_id = uuid_text(session.get("id"))
    path = {"session_id": session_id}
    file_types = {}
    known_files = set()
    selected_types = (venue_draft.seat_map_types or [layout_type] * (len(upload_ids) - 1)) if venue_draft else []
    for index, upload_id in enumerate(upload_ids, 1):
        session = await backend.stage_import(
            "uploadVenueImportFiles",
            path=path,
            form={"revision": str(_revision(session, session_id))},
            files=[("files", (f"layout-{index}.svg", uploads[upload_id], "image/svg+xml"))],
        )
        current_files = rows(session, "files")
        if venue_draft is not None:
            added = [file for file in current_files if uuid_text(file.get("id")) not in known_files]
            expected_role = "OVERVIEW" if index == 1 else "SEAT_LAYOUT"
            if len(added) != 1 or added[0].get("role") != expected_role:
                raise ToolError("INVALID_SEAT_LAYOUT", message="Tệp SVG không đúng loại hoặc bị trùng.")
            if index > 1:
                file_types[uuid_text(added[0].get("id"))] = selected_types[index - 2]
        known_files = {uuid_text(file.get("id")) for file in current_files}
    files = rows(session, "files")
    draft["file_layout_types"] = file_types or {
        uuid_text(file.get("id")): layout_type for file in files if file.get("role") == "SEAT_LAYOUT"
    }
    session = await backend.stage_import(
        "updateVenueImport",
        path=path,
        body={"revision": _revision(session, session_id), "draft_data": draft},
    )
    revision = _revision(session, session_id)
    body = {"revision": revision}
    preview = await backend.read("previewVenueImport", path=path, body=body)
    if preview.get("session_id") != session_id or preview.get("revision") != revision:
        raise ToolError("INVALID_TOOL_RESULT")
    preview_block = build_venue_import_preview(
        preview,
        rows(session, "files"),
        venue | {"venue_id": venue_id},
        layout_name=layout_name,
        layout_type=layout_type,
    )
    deps.blocks.append(preview_block)
    if not preview_block.valid:
        raise ToolError("INVALID_SEAT_LAYOUT")

    sellable_zones = [zone for zone in preview_block.zones if zone.capacity > 0]
    display = {
        "session_id": session_id,
        "revision": revision,
        "venue_name": preview_block.venue.name,
        "sellable_zones": len(sellable_zones),
        "sellable_seats": sum(zone.capacity for zone in sellable_zones),
        "total_zones": preview_block.summary.zones,
        "rows": [
            _row("Sơ đồ", layout_name),
            _row("Loại", layout_type),
            _row("Số khu", preview_block.summary.zones),
            _row("Số ghế", preview_block.summary.seats),
        ],
    }
    return path, body, display


@_admin_proposal(Operation.UPDATE_ZONE_SALES)
async def propose_update_zone_sales(
    ctx: RunContext[TurnDeps], event_id: UUID, zone_ids: ZoneIdList, sales_enabled: bool
) -> dict:
    """Đề xuất bật hoặc tắt bán một hay nhiều khu của sự kiện DRAFT. → updateZoneSales"""
    await require_ref(ctx.deps, "EVENT", event_id)
    for zone_id in zone_ids:
        await require_ref(ctx.deps, "ZONE", zone_id)
    path = {"event_id": str(event_id)}
    event = await read_event(ctx.deps.backend, path["event_id"])
    status = event.get("status")
    if status != "DRAFT":
        if status in {"PUBLISHED", "CANCELLED"}:
            raise ToolError("EVENT_LOCKED")
        raise ToolError("INVALID_TOOL_RESULT")
    if not event.get("seat_layout_id"):
        raise ToolError("VALIDATION_ERROR")
    layout_id = uuid_text(event["seat_layout_id"])
    layout = await read_layout(ctx.deps.backend, layout_id)
    before = zone_sales_snapshot(event, layout, [str(z) for z in zone_ids])
    zones = layout_zone_map(layout)
    disabled_set = set(before["disabled_zone_ids"])
    display_names = {}
    for assignment in rows(event, "zone_prices"):
        zid = uuid_text(assignment.get("zone_id"))
        custom = assignment.get("display_name")
        if custom is not None and not isinstance(custom, str):
            raise ToolError("INVALID_TOOL_RESULT")
        if isinstance(custom, str) and custom.strip():
            display_names[zid] = custom.strip()

    state_label = {True: "Bật bán", False: "Không bán"}
    confirm_rows = [_row("Sự kiện", _required(event.get("title")))]
    for zone_id in zone_ids:
        zid = str(zone_id)
        zone_info = zones[zid]
        zone_name = display_names.get(zid) or zone_info["name"]
        zone_code = zone_info["code"]
        before_enabled = zid not in disabled_set
        confirm_rows.append(
            _row(f"{zone_name} ({zone_code})", f"{state_label[before_enabled]} → {state_label[sales_enabled]}")
        )

    body = {"zone_ids": [str(z) for z in zone_ids], "sales_enabled": sales_enabled}
    return path, body, {"rows": confirm_rows}, {"before": before}


ADMIN_WORKFLOW_TOOLS = (
    propose_cancel_event,
    propose_cancel_showtime,
    propose_seat_layout,
    propose_update_event_visibility,
    propose_update_zone_sales,
    start_new_venue,
)
