"""Kiểm tra điều kiện công bố và dựng thẻ cho sự kiện Admin."""

from datetime import UTC, datetime

from vingo_agent.actions.specs.admin_workflows import layout_zone_map, read_event, read_layout
from vingo_agent.schemas.blocks import PublishCheck, PublishCondition
from vingo_agent.tools.base import ToolError
from vingo_agent.tools.catalog import price_tiers, uuid_text, zone_prices
from vingo_agent.tools.projections import admin_event_detail


async def publish_checks(backend, event_id):
    event = await read_event(backend, event_id)
    detail = admin_event_detail(event)
    if detail.status != "DRAFT":
        raise ToolError("EVENT_LOCKED")
    zones = {}
    if detail.layout_id is not None:
        layout = await read_layout(backend, str(detail.layout_id))
        zones = layout_zone_map(layout)
    disabled = {str(zone_id) for zone_id in detail.disabled_zone_ids}
    enabled = {zone_id: zone for zone_id, zone in zones.items() if zone_id not in disabled}
    prices = {tier["id"]: tier["price"] for tier in price_tiers(event)}
    assigned = {row["zone_id"]: row["price_tier_id"] for row in zone_prices(event)}
    missing = [zone["code"] for zone_id, zone in enabled.items() if assigned.get(zone_id) not in prices]
    now = datetime.now(UTC)
    ready = any(
        show.status != "CANCELLED"
        and show.cancelled_at is None
        and show.sale_closes_at is not None
        and datetime.fromisoformat(show.sale_closes_at) > now
        for show in detail.showtimes
    )
    poster = bool(detail.poster_mobile_url and detail.poster_desktop_url)
    price_detail = "Thiếu giá cho khu " + ", ".join(missing) if missing else "Mọi khu bật bán đã có giá"
    if enabled and not missing:
        values = [prices[assigned[zone_id]] for zone_id in enabled]
        low, high = (f"{value:,}".replace(",", ".") for value in (min(values), max(values)))
        price_detail += f" · {low} đ" if low == high else f" · {low} – {high} đ"
    checks = [
        PublishCondition(
            key="SHOWTIMES",
            state="PASS" if ready else "FAIL",
            label="Suất diễn",
            detail="Có suất còn hạn bán" if ready else "Cần ít nhất một suất chưa huỷ và còn hạn bán",
        ),
        PublishCondition(
            key="ZONES_ENABLED",
            state="PASS" if enabled else "FAIL",
            label="Khu mở bán",
            detail=f"{len(enabled)}/{len(zones)} khu bật bán" if enabled else "Cần ít nhất một khu bật bán",
        ),
        PublishCondition(key="PRICES", state="FAIL" if missing else "PASS", label="Giá", detail=price_detail),
        PublishCondition(
            key="POSTER",
            state="PASS" if poster else "WARN",
            label="Poster",
            detail="Đã có poster di động và desktop" if poster else "Thiếu poster di động hoặc desktop",
        ),
    ]
    return PublishCheck(event_id=uuid_text(event_id), title=detail.title, checks=checks)
