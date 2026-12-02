"""Form và đề xuất cấu hình sự kiện cho Admin Copilot."""

from asyncio import Semaphore, TaskGroup
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from functools import wraps
from typing import Annotated
from uuid import UUID

from pydantic import AwareDatetime, Field, ValidationError
from pydantic_ai import RunContext

from vingo_agent.actions.proposals import Operation
from vingo_agent.actions.specs.admin_workflows import as_record, layout_zone_map, read_event, read_layout
from vingo_agent.actions.specs.event_pricing import pricing_snapshot
from vingo_agent.config import get_settings
from vingo_agent.persistence.repositories import latest_turn_blocks
from vingo_agent.schemas import blocks
from vingo_agent.schemas.chat import EventCategory, PricingTier, Role, Strict, VenueName
from vingo_agent.tools.base import ToolError, TurnDeps, ok, require_ref
from vingo_agent.tools.catalog import price_tiers, uuid_text, zone_prices
from vingo_agent.tools.pricing_rules import ZoneRule, classify_near_field
from vingo_agent.tools.projections import admin_event_detail, project
from vingo_agent.tools.proposals import _admin_proposal, _changes

PALETTE = ("#E4572E", "#F2B134", "#4EA8DE", "#7BC67E", "#9B6BDF", "#2BB0A8")


def _form_tool(tool):
    @wraps(tool)
    async def show_form(ctx: RunContext[TurnDeps], *args, **kwargs):
        deps = ctx.deps
        if deps.principal.role != Role.ADMIN or not get_settings().agent_admin_workflows_enabled:
            raise ToolError("FORBIDDEN")
        try:
            block = await tool(ctx, *args, **kwargs)
        except ValidationError:
            raise ToolError("INVALID_TOOL_RESULT") from None
        deps.blocks.append(block)
        return ok(tool.__name__, {"status": "FORM_OPENED"}, observed_at=datetime.now(UTC))

    return show_form


async def _layout_labels(backend, layout, venue=None):
    venue_id = uuid_text(layout.get("venue_id"))
    if not isinstance(venue, dict) or venue.get("id") != venue_id or not venue.get("name"):
        venue = as_record(await backend.read("getAdminVenue", path={"venue_id": venue_id}), venue_id)
    return {
        "layout_id": layout["id"],
        "venue_id": venue_id,
        "venue_name": venue.get("name"),
        "layout_name": layout.get("name"),
        "layout_type": layout.get("layout_type"),
    }


async def _event_layout(backend, event_id):
    event = await read_event(backend, str(event_id))
    if event.get("status") == "CANCELLED":
        raise ToolError("EVENT_LOCKED")
    if not event.get("seat_layout_id"):
        raise ToolError("VALIDATION_ERROR")
    return event, await read_layout(backend, uuid_text(event["seat_layout_id"]))


@_form_tool
async def start_new_event(
    ctx: RunContext[TurnDeps],
    category: EventCategory | None = None,
    title: VenueName | None = None,
    home_team: str | None = None,
    away_team: str | None = None,
    league: str | None = None,
    round: str | None = None,
    max_tickets_per_order: Annotated[int, Field(strict=True, ge=1, le=20)] | None = None,
    seat_layout_id: UUID | None = None,
) -> blocks.EventForm:
    """Mở form khi admin muốn tạo sự kiện. Điền thông tin admin đã nói, không tự bịa. → getSeatLayout"""
    deps = ctx.deps
    summary = None
    if seat_layout_id is not None:
        await require_ref(deps, "LAYOUT", seat_layout_id)
        layout = await read_layout(deps.backend, str(seat_layout_id))
        labels = await _layout_labels(deps.backend, layout)
        summary = blocks.EventFormLayout(**labels, zone_count=len(layout_zone_map(layout)))
    prefill = blocks.EventFormPrefill(
        category=category,
        title=title,
        home_team=home_team,
        away_team=away_team,
        league=league,
        round=round,
        max_tickets_per_order=max_tickets_per_order,
        seat_layout_id=seat_layout_id,
    )
    return blocks.EventForm(prefill=prefill, layout=summary)


@_form_tool
async def start_new_showtime(
    ctx: RunContext[TurnDeps],
    event_id: UUID,
    starts_at: AwareDatetime | None = None,
    ends_at: AwareDatetime | None = None,
    sale_opens_at: AwareDatetime | None = None,
    sale_closes_at: AwareDatetime | None = None,
) -> blocks.ShowtimeDraftForm:
    """Mở form khi admin muốn tạo suất. Điền giờ admin đã nói, không tự bịa. → getAdminEvent"""
    deps = ctx.deps
    await require_ref(deps, "EVENT", event_id)
    return await build_showtime_form(
        deps.backend,
        event_id,
        starts_at=starts_at,
        ends_at=ends_at,
        sale_opens_at=sale_opens_at,
        sale_closes_at=sale_closes_at,
    )


async def build_showtime_form(
    backend,
    event_id: UUID,
    *,
    starts_at: AwareDatetime | None = None,
    ends_at: AwareDatetime | None = None,
    sale_opens_at: AwareDatetime | None = None,
    sale_closes_at: AwareDatetime | None = None,
) -> blocks.ShowtimeDraftForm:
    event, layout = await _event_layout(backend, event_id)
    detail = admin_event_detail(event)
    labels = await _layout_labels(backend, layout, event.get("venue"))
    starts_at, ends_at, sale_opens_at, sale_closes_at = (
        value.astimezone(UTC) if value is not None else None
        for value in (starts_at, ends_at, sale_opens_at, sale_closes_at)
    )
    if starts_at is not None:
        ends_at = ends_at or starts_at + timedelta(hours=2 if detail.category == "FOOTBALL" else 3)
        sale_closes_at = sale_closes_at or starts_at - timedelta(hours=2)
    return blocks.ShowtimeDraftForm(
        event_id=event_id,
        event_title=detail.title,
        event_status=detail.status,
        layout=blocks.ShowtimeFormLayout(**labels),
        prefill=blocks.ShowtimeFormPrefill(
            starts_at=starts_at,
            ends_at=ends_at,
            sale_opens_at=sale_opens_at,
            sale_closes_at=sale_closes_at,
        ),
        showtimes=[
            blocks.ExistingShowtime(showtime_id=show.showtime_id, starts_at=show.starts_at, status=show.status)
            for show in detail.showtimes
        ],
    )


class ZoneTierSuggestion(Strict):
    zone_code: VenueName
    tier_name: VenueName


@_form_tool
async def start_event_pricing(
    ctx: RunContext[TurnDeps],
    event_id: UUID,
    tiers: list[PricingTier] | None = None,
    assignments: list[ZoneTierSuggestion] | None = None,
    disabled_zone_codes: list[str] | None = None,
    zone_rules: list[ZoneRule] | None = None,
    default_tier: VenueName | None = None,
) -> blocks.EventPricingForm:
    """Mở form mới với gợi ý của admin, kể cả khi đang có form giá mở và admin nhắn chỉnh.
    Dùng assignments cho mã khu cụ thể, zone_rules cho khán đài, tầng, gần sân, mã chứa chữ hoặc loại khu.
    Mỗi rule có ít nhất một điều kiện; các điều kiện cùng đúng, rule trước thắng rule sau.
    Khi admin nói "còn lại" hoặc "các khu khác", phải đặt default_tier.
    Ví dụ "VIP01, VIP02 giá 1 triệu, còn lại NORMAL 500k": khai báo hai hạng VIP và NORMAL
    trong tiers, gán VIP01 và VIP02 vào VIP qua assignments, đặt default_tier="NORMAL".
    Ví dụ "gần sân VIP, còn lại NORMAL": zone_rules=[{"tier_name":"VIP","near_field":true}],
    default_tier="NORMAL". Code dùng tầng hoặc bounds để chọn khu; không hỏi lại khi sơ đồ có dữ liệu.
    Khi admin nói "gán giúp" hoặc "tự gán" và đã có hạng, tự gán ngay, không hỏi lại.
    Bỏ tiers nếu giữ tên và giá cũ. Gán hạng đắt nhất cho near_field, hạng rẻ nhất làm default_tier.
    Nếu nhiều hạng cùng giá cao nhất, chia các khu near_field theo khán đài.
    Ví dụ Mỹ Đình: VIP 1 và VIP 2 cùng 1 triệu, NORMAL 500.000. Gửi hai rule near_field=true,
    VIP 1 với stands=["A","B"], VIP 2 với stands=["C","D"], và default_tier="NORMAL".
    Nói ngắn cách gán đã điền trong form sau khi tool thành công.
    → getAdminEvent"""
    deps = ctx.deps
    await require_ref(deps, "EVENT", event_id)
    return await build_pricing_form(
        deps.backend,
        event_id,
        conversation_id=deps.conversation_id,
        tiers=tiers,
        assignments=assignments,
        disabled_zone_codes=disabled_zone_codes,
        zone_rules=zone_rules,
        default_tier=default_tier,
    )


def _apply_zone_rules(zones_by_code, rules, tier_names, zone_hints):
    near_field = classify_near_field(zones_by_code) if any(rule.near_field is not None for rule in rules) else {}
    rule_summaries = defaultdict(list)
    for index, rule in enumerate(rules, start=1):
        criteria = rule.describe()
        label = f"Quy tắc {index} ({rule.tier_name} · {criteria or 'thiếu điều kiện'})"
        if rule.tier_name not in tier_names:
            raise ToolError("INVALID_ARGUMENT", message=f"{label}: hạng vé chưa có.")
        matches = [
            code for code, zone in zones_by_code.items() if criteria and rule.matches(zone, near_field.get(code))
        ]
        if not matches:
            raise ToolError("INVALID_ARGUMENT", message=f"{label}: không khớp khu nào.")
        unassigned = [code for code in matches if code not in zone_hints]
        zone_hints.update(dict.fromkeys(unassigned, rule.tier_name))
        if unassigned:
            rule_summaries[rule.tier_name].append(f"{criteria} · {len(unassigned)} khu")
    return rule_summaries


async def build_pricing_form(
    backend,
    event_id: UUID,
    *,
    conversation_id: UUID,
    tiers: list[PricingTier] | None = None,
    assignments: list[ZoneTierSuggestion] | None = None,
    disabled_zone_codes: list[str] | None = None,
    zone_rules: list[ZoneRule] | None = None,
    default_tier: VenueName | None = None,
) -> blocks.EventPricingForm:
    event, layout = await _event_layout(backend, event_id)
    detail = admin_event_detail(event)
    labels = await _layout_labels(backend, layout, event.get("venue"))
    current = price_tiers(event)
    by_id = {tier["id"]: tier["name"] for tier in current}
    by_name = {tier["name"]: tier for tier in current}
    target = {"type": "EventPricingForm", "event_id": str(event_id)}
    previous_blocks = await latest_turn_blocks(conversation_id, matching_block=target)
    previous = next(
        (
            blocks.EventPricingForm.model_validate(block)
            for block in reversed(previous_blocks)
            if block.get("type") == target["type"] and block.get("event_id") == target["event_id"]
        ),
        None,
    )
    previous_tiers = {tier.name: tier for tier in previous.tiers if tier.suggested} if previous else {}
    new_tiers = {tier.name: tier for tier in tiers or []}
    suggestions = previous_tiers | new_tiers
    zone_hints = {item.zone_code: item.tier_name for item in assignments or []}
    disabled_hints = set(disabled_zone_codes or []) if detail.status == "DRAFT" else set()
    zones = layout_zone_map(layout)
    codes = {zone["code"] for zone in zones.values()}
    tier_names = by_name.keys() | suggestions.keys()
    if (
        len(new_tiers) != len(tiers or [])
        or len(zone_hints) != len(assignments or [])
        or (zone_hints.keys() | disabled_hints) - codes
        or set(zone_hints.values()) - tier_names
    ):
        raise ToolError("INVALID_ARGUMENT")
    assigned = {row["zone_id"]: by_id.get(row["price_tier_id"]) for row in zone_prices(event)}
    disabled = {str(zone_id) for zone_id in detail.disabled_zone_ids}
    summaries_by_tier = {}
    if previous is not None and previous.layout.layout_id == UUID(str(layout["id"])):
        preserve_assignments = assignments is None and zone_rules is None and default_tier is None
        for zone in previous.zones:
            zone_id = str(zone.zone_id)
            if not zone.suggested or zone_id not in zones or zones[zone_id]["code"] != zone.code:
                continue
            if disabled_zone_codes is None and detail.status == "DRAFT" and not zone.sales_enabled:
                disabled_hints.add(zone.code)
            if preserve_assignments and zone.tier_name in tier_names:
                zone_hints[zone.code] = zone.tier_name
        if preserve_assignments:
            summaries_by_tier = {tier.name: tier.rule_summary for tier in previous.tiers}
    zones_by_code = {
        code: item | {"code": code} for item in layout["zones"] for code in [zones[uuid_text(item["id"])]["code"]]
    }
    rule_summaries = _apply_zone_rules(zones_by_code, zone_rules or [], tier_names, zone_hints)
    if default_tier is not None:
        if default_tier not in tier_names:
            raise ToolError("INVALID_ARGUMENT", message=f"Hạng vé mặc định {default_tier} chưa có.")
        remaining = [
            zone["code"]
            for zone_id, zone in zones.items()
            if zone_id not in disabled
            and not assigned.get(zone_id)
            and zone["code"] not in zone_hints
            and zone["code"] not in disabled_hints
        ]
        zone_hints.update(dict.fromkeys(remaining, default_tier))
        if remaining:
            rule_summaries[default_tier].append(f"các khu còn lại · {len(remaining)} khu")
    summaries_by_tier.update({name: f"{name} · " + " / ".join(parts) for name, parts in rule_summaries.items()})
    return blocks.EventPricingForm(
        event_id=event_id,
        event_title=detail.title,
        event_status=detail.status,
        layout=blocks.PricingFormLayout(**labels),
        tiers=[
            blocks.EventPricingTier(
                price_tier_id=by_name.get(name, {}).get("id"),
                name=name,
                price=suggestions[name].price if name in suggestions else by_name[name]["price"],
                color=(suggestions[name].color if name in suggestions else None)
                or (previous_tiers[name].color if name in previous_tiers else None)
                or by_name.get(name, {}).get("color")
                or PALETTE[index % len(PALETTE)],
                suggested=name in suggestions,
                rule_summary=summaries_by_tier.get(name),
            )
            for index, name in enumerate(dict.fromkeys((*by_name, *suggestions)))
        ],
        zones=[
            blocks.EventPricingZone(
                zone_id=zone_id,
                code=code,
                label=zones[zone_id]["name"],
                kind=item.get("kind"),
                capacity=item.get("capacity") if item.get("kind") == "STANDING" else None,
                tier_name=zone_hints.get(code, assigned.get(zone_id)),
                sales_enabled=zone_id not in disabled and code not in disabled_hints,
                suggested=code in zone_hints or code in disabled_hints,
            )
            for item in layout["zones"]
            for zone_id in [uuid_text(item["id"])]
            for code in [zones[zone_id]["code"]]
        ],
    )


async def _pricing_display(backend, path, layout, zones, tiers, assignments, disabled):
    layout_id = uuid_text(layout["id"])
    pricing_tiers = [{key: tier[key] for key in ("name", "price", "color")} for tier in tiers]
    names_by_id = {tier["id"]: tier["name"] for tier in tiers if tier["id"] is not None}
    names_by_zone = {
        row["zone_id"]: row.get("tier_name") or names_by_id.get(row.get("price_tier_id")) for row in assignments
    }
    capacities = {uuid_text(zone["id"]): zone for zone in layout["zones"]}
    pricing_zones = [
        {
            "zone_id": zone_id,
            "code": zone["code"],
            "tier_name": names_by_zone.get(zone_id),
            "sales_enabled": zone_id not in disabled,
        }
        for zone_id, zone in zones.items()
    ]
    summary = {tier["name"]: {**tier, "zone_count": 0, "seat_count": 0} for tier in pricing_tiers}
    # Layout không chứa số ghế từng khu ngồi. Giới hạn số lượt đọc chạy cùng lúc.
    slots = Semaphore(8)

    async def zone_count(zone_id):
        zone = capacities[zone_id]
        if zone["kind"] == "STANDING":
            return zone["capacity"]
        async with slots:
            detail = as_record(
                await backend.read("getSeatLayoutZone", path={"layout_id": layout_id, "zone_id": zone_id}), zone_id
            )
        rows = detail.get("rows")
        if not isinstance(rows, list) or any(
            not isinstance(row, dict) or not isinstance(row.get("seats"), list) for row in rows
        ):
            raise ToolError("INVALID_TOOL_RESULT")
        return sum(len(row["seats"]) for row in rows)

    counts = []
    try:
        async with TaskGroup() as group:
            for zone in pricing_zones:
                if zone["sales_enabled"]:
                    counts.append((summary[zone["tier_name"]], group.create_task(zone_count(zone["zone_id"]))))
    except* ToolError as errors:
        raise errors.exceptions[0] from None

    for tier, count in counts:
        tier["zone_count"] += 1
        tier["seat_count"] += count.result()
    return {**path, "layout_id": layout_id, "tiers": pricing_tiers, "zones": pricing_zones}, list(summary.values())


@_admin_proposal(Operation.UPDATE_EVENT_PRICING)
async def propose_event_pricing(ctx: RunContext[TurnDeps], event_id: UUID) -> dict:
    """Đề xuất cấu hình giá gộp sau khi admin gửi form của đúng sự kiện.
    → putPriceTiers, putZonePrices, updateZoneSales"""
    deps = ctx.deps
    draft = deps.pricing_draft
    if draft is None or draft.event_id != event_id:
        raise ToolError("FORM_REQUIRED")
    await require_ref(deps, "EVENT", event_id)
    event, layout = await _event_layout(deps.backend, event_id)
    path = {"event_id": str(event_id)}
    before = pricing_snapshot(event)
    zones = layout_zone_map(layout)
    wanted = {str(zone.zone_id): zone.tier_name for zone in draft.zones}
    if wanted.keys() != zones.keys():
        raise ToolError("VALIDATION_ERROR")

    disabled = {zone_id for zone_id, tier_name in wanted.items() if tier_name is None}
    was_disabled = set(before["disabled_zone_ids"])
    if disabled != was_disabled and before["status"] != "DRAFT":
        raise ToolError("EVENT_LOCKED")

    current_tiers = before["price_tiers"]
    by_id = {item["id"]: item for item in current_tiers}
    by_name = {item["name"]: item for item in current_tiers}
    new_tiers = []
    used_ids = set()
    for tier in draft.tiers:
        current = by_name.get(tier.name, {})
        if tier.price_tier_id is not None:
            current = by_id.get(str(tier.price_tier_id))
            if current is None:
                raise ToolError("INVALID_REFERENCE")
        identifier = current.get("id")
        if identifier is not None:
            if identifier in used_ids:
                raise ToolError("INVALID_ARGUMENT")
            used_ids.add(identifier)
        new_tiers.append(
            {
                "id": identifier,
                "name": tier.name,
                "price": tier.price,
                "color": tier.color if tier.color is not None else current.get("color"),
            }
        )
    display_tiers = new_tiers.copy()
    new_tiers.sort(key=lambda tier: tier["id"] or tier["name"])
    tier_ids = {tier["name"]: tier["id"] for tier in new_tiers}
    names_by_id = {tier_id: name for name, tier_id in tier_ids.items() if tier_id is not None}
    current_assignments = {row["zone_id"]: row for row in before["zone_prices"]}
    target_assignments = []
    comparable = []
    for zone_id, name in sorted(wanted.items()):
        current = current_assignments.get(zone_id, {})
        if name is None and zone_id in was_disabled:
            # PUT giữ nguyên cấu hình của khu đã tắt bán nếu không gửi khu đó.
            if current:
                comparable.append(current)
            continue
        if name is None:
            # Giữ giá hiện tại khi tắt bán nếu hạng vẫn còn trong form.
            name = names_by_id.get(current.get("price_tier_id"))
        if name is not None:
            row = {"zone_id": zone_id, "display_name": current.get("display_name")}
            tier_id = tier_ids[name]
            comparable.append({**row, "price_tier_id": tier_id} if tier_id else {**row, "tier_name": name})
            target_assignments.append({k: v for k, v in {**row, "tier_name": name}.items() if v is not None})

    changes = [
        change
        for change in _changes(
            before, {"price_tiers": new_tiers, "zone_prices": comparable, "disabled_zone_ids": sorted(disabled)}
        )
        if change["before"] != change["after"]
    ]
    step_names = {"price_tiers": "PRICE_TIERS", "zone_prices": "ZONE_PRICES", "disabled_zone_ids": "ZONE_SALES"}
    steps = [step_names[change["field"]] for change in changes]
    if not steps:
        # Form gửi lại y như cấu hình hiện tại: không có gì để xác nhận.
        raise ToolError("INVALID_ARGUMENT")
    body = {
        "price_tiers": [{k: v for k, v in tier.items() if v is not None} for tier in new_tiers],
        "zone_prices": target_assignments,
        "zone_sales": [
            {"zone_ids": sorted(ids), "sales_enabled": enabled}
            for ids, enabled in ((disabled - was_disabled, False), (was_disabled - disabled, True))
            if ids
        ],
    }
    pricing, tier_summary = await _pricing_display(
        deps.backend, path, layout, zones, display_tiers, comparable, disabled
    )
    display = {
        **path,
        "title": admin_event_detail(event).title,
        "steps": steps,
        "changes": changes,
        "pricing": pricing,
        "summary": {"enabled_zones": len(zones) - len(disabled), "total_zones": len(zones), "tiers": tier_summary},
        "tier_names": {
            **{tier["id"]: tier["name"] for tier in current_tiers},
            **{tier["id"]: tier["name"] for tier in new_tiers if tier["id"]},
        },
        "zone_names": {zone_id: zone["code"] for zone_id, zone in zones.items()},
    }
    preview_body = [
        {"zone_id": zone_id, "price_tier_id": tier_ids[name]}
        for zone_id, name in sorted(wanted.items())
        if name is not None and tier_ids[name] is not None
    ]
    if preview_body:
        try:
            raw = await deps.backend.read("previewZonePrices", path=path, body=preview_body)
            preview, _ = project("previewZonePrices", raw, role="ADMIN", requested=path)
        except ToolError:
            pass
        else:
            display["preview"] = preview
            display["summary"]["estimated_skus"] = len(zones) - len(disabled)
    return path, body, display, {"before": before, "steps": steps}


EVENT_WORKFLOW_TOOLS = (start_new_event, start_new_showtime, start_event_pricing, propose_event_pricing)
