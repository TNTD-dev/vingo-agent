from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import httpx
import pytest
from pydantic import ValidationError

from vingo_agent.actions import execution
from vingo_agent.actions import proposals as pending
from vingo_agent.actions.confirm import result_blocks
from vingo_agent.actions.registry import get_spec
from vingo_agent.agents.registry import tools_for
from vingo_agent.api.auth import Principal
from vingo_agent.config import get_settings
from vingo_agent.guardrails.tool import guarded_tool
from vingo_agent.schemas.chat import Role, SendMessageRequest
from vingo_agent.tools import base, event_workflows, proposals
from vingo_agent.tools.pricing_rules import classify_near_field

TIMES = {
    "sale_opens_at": "2030-12-07T02:00:00Z",
    "sale_closes_at": "2030-12-12T10:00:00Z",
    "starts_at": "2030-12-12T12:00:00Z",
    "ends_at": "2030-12-12T14:00:00Z",
}
EVENT = {
    "title": "Trận đấu",
    "category": "FOOTBALL",
    "home_team": "A",
    "away_team": "B",
    "seat_layout_id": str(uuid4()),
}


def message(**draft):
    return SendMessageRequest(command_id=uuid4(), text="Gửi form", **draft)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d["event_draft"].update(title=" "),
        lambda d: d["event_draft"].pop("seat_layout_id"),
        lambda d: d["event_draft"].update(home_team=None),
        lambda d: d["event_draft"].update(max_tickets_per_order=True),
        lambda d: d["showtime_draft"].update(starts_at="2030-12-12T12:00:00"),
        lambda d: d["showtime_draft"].update(starts_at=1923307200),
        lambda d: d["showtime_draft"].update(sale_closes_at=d["showtime_draft"]["ends_at"]),
        lambda d: d["pricing_draft"]["tiers"][0].update(price=0),
        lambda d: d["pricing_draft"]["tiers"][0].update(price=-1),
        lambda d: d["pricing_draft"]["tiers"][0].update(price="100"),
        lambda d: d["pricing_draft"]["tiers"].append({"name": " VIP ", "price": 100}),
        lambda d: d["pricing_draft"]["zones"][0].update(tier_name="NO_SUCH_TIER"),
        lambda d: d["pricing_draft"]["zones"].extend(d["pricing_draft"]["zones"][:1]),
    ],
)
def test_eventDrafts_rejectInvalidFields_andMultipleDrafts(mutate):
    drafts = {
        "event_draft": EVENT.copy(),
        "showtime_draft": {"event_id": str(uuid4()), **TIMES},
        "pricing_draft": {
            "event_id": str(uuid4()),
            "tiers": [{"name": "VIP", "price": 100}],
            "zones": [{"zone_id": str(uuid4()), "tier_name": "VIP"}],
        },
    }
    with pytest.raises(ValidationError, match="Mỗi tin nhắn"):
        message(**drafts)
    mutate(drafts)
    for name, draft in drafts.items():
        try:
            message(**{name: draft})
        except ValidationError:
            break
    else:
        pytest.fail("Draft không hợp lệ đã được chấp nhận")


@pytest.fixture
def setup_event(monkeypatch):
    monkeypatch.setenv("AGENT_ADMIN_WORKFLOWS_ENABLED", "true")
    get_settings.cache_clear()
    create = AsyncMock(return_value=(uuid4(), 1))
    monkeypatch.setattr(pending, "create", create)
    known = AsyncMock(return_value=True)
    monkeypatch.setattr(base.repositories, "has_ref", known)
    monkeypatch.setattr(event_workflows, "latest_turn_blocks", AsyncMock(return_value=[]))
    zones = [
        {"id": str(uuid4()), "code": code, "label": f"Khu {code}", "kind": "SEATED", "capacity": 10} for code in "ABC"
    ]
    venue = {"id": str(uuid4()), "name": "Pleiku"}
    layout = {"id": str(uuid4()), "name": "Sơ đồ", "venue_id": venue["id"], "layout_type": "FOOTBALL", "zones": zones}
    event = {
        "id": str(uuid4()),
        "title": "Trận đấu",
        "category": "FOOTBALL",
        "status": "DRAFT",
        "seat_layout_id": layout["id"],
        "venue": venue,
        "showtimes": [],
        "price_tiers": [{"id": str(uuid4()), "name": "Vip", "price": 100}],
        "zone_prices": [],
        "disabled_zone_ids": [],
    }
    backend = AsyncMock()

    async def read(operation, **kwargs):
        if operation == "getSeatLayoutZone":
            zone_id = kwargs["path"]["zone_id"]
            return {"id": zone_id, "rows": [{"seats": [{}] * 6}, {"seats": [{}] * 4}]}
        return {
            "getAdminEvent": event,
            "getSeatLayout": layout,
            "getAdminVenue": venue,
            "previewZonePrices": {"event_id": event["id"], "zones": [], "total_sku_count": 10},
        }[operation]

    backend.read.side_effect = read
    ctx = SimpleNamespace(deps=base.TurnDeps(Principal(uuid4(), Role.ADMIN, "token"), uuid4(), uuid4(), backend))
    yield SimpleNamespace(
        ctx=ctx,
        create=create,
        known=known,
        event=event,
        layout=layout,
        zones=zones,
        backend=backend,
        event_id=event["id"],
        tools=tools_for(Role.ADMIN),
    )
    get_settings.cache_clear()


async def test_createEvent_usesOnlyDraftBody(setup_event):
    e = setup_event
    e.ctx.deps.event_draft = message(event_draft=EVENT | {"poster_mobile_url": "https://example.com/a.png"}).event_draft
    result = await proposals.propose_create_event(e.ctx, "Tên sai", "CONCERT", league="Sai", seat_layout_id=uuid4())
    assert result["ok"]
    assert e.create.call_args.kwargs["payload"]["body"] == EVENT | {"poster_mobile_url": "https://example.com/a.png"}
    e.backend.write.assert_not_called()


async def test_createShowtime_usesDraftEventTimesAndEventLayout(setup_event):
    e = setup_event
    e.ctx.deps.showtime_draft = message(showtime_draft={"event_id": e.event_id, **TIMES}).showtime_draft
    result = await proposals.propose_create_showtime(e.ctx, uuid4(), uuid4(), *[datetime.now(UTC)] * 4)
    assert result["ok"]
    assert e.create.call_args.kwargs["payload"] == {
        "path": {"event_id": e.event_id},
        "body": {
            **{key: value.replace("Z", "+00:00") for key, value in TIMES.items()},
            "seat_layout_id": e.layout["id"],
        },
    }
    e.backend.write.assert_not_called()


async def test_startNewEvent_loadsSelectedLayout_andRejectsUnknownRef(setup_event):
    e = setup_event
    tool = guarded_tool("start_new_event", e.tools["start_new_event"])
    assert (await tool.function(e.ctx, seat_layout_id=e.layout["id"], title="Đã biết"))["ok"]
    block = e.ctx.deps.blocks[0].model_dump(mode="json")
    assert block["layout"] == {
        "layout_id": e.layout["id"],
        "venue_id": e.layout["venue_id"],
        "venue_name": "Pleiku",
        "layout_name": "Sơ đồ",
        "layout_type": "FOOTBALL",
        "zone_count": 3,
    }
    assert block["prefill"] == {"seat_layout_id": e.layout["id"], "title": "Đã biết"}
    e.known.return_value = False
    assert (await tool.function(e.ctx, seat_layout_id=e.layout["id"]))["error"]["code"] == "INVALID_REFERENCE"
    e.backend.write.assert_not_called()


@pytest.mark.parametrize("category,hours", [("FOOTBALL", 2), ("CONCERT", 3)])
async def test_startNewShowtime_suggestsRelativeTimes_onlyFromStart(setup_event, category, hours):
    e = setup_event
    e.event["category"] = e.layout["layout_type"] = category
    tool = guarded_tool("start_new_showtime", e.tools["start_new_showtime"])
    assert (await tool.function(e.ctx, event_id=e.event_id, starts_at=TIMES["starts_at"]))["ok"]
    prefill = e.ctx.deps.blocks[-1].prefill
    assert prefill.ends_at == prefill.starts_at + timedelta(hours=hours)
    assert prefill.sale_closes_at == prefill.starts_at - timedelta(hours=2)
    assert prefill.sale_opens_at is None
    assert (await tool.function(e.ctx, event_id=e.event_id))["ok"]
    assert e.ctx.deps.blocks[-1].prefill.model_dump() == {}
    e.event["status"] = "CANCELLED"
    assert (await tool.function(e.ctx, event_id=e.event_id))["error"]["code"] == "EVENT_LOCKED"
    e.backend.write.assert_not_called()


async def test_startEventPricing_mergesSuggestions_andValidatesZones(setup_event):
    e = setup_event
    tool = guarded_tool("start_event_pricing", e.tools["start_event_pricing"])
    result = await tool.function(
        e.ctx,
        event_id=e.event_id,
        tiers=[{"name": "Vip", "price": 300}, {"name": "Regular", "price": 150}],
        assignments=[{"zone_code": "A", "tier_name": "Regular"}],
        disabled_zone_codes=["C"],
    )
    assert result["ok"]
    block = e.ctx.deps.blocks[0].model_dump(mode="json")
    assert [(t["price_tier_id"], t["price"], t["color"], t["suggested"]) for t in block["tiers"]] == [
        (e.event["price_tiers"][0]["id"], 300, "#E4572E", True),
        (None, 150, "#F2B134", True),
    ]
    assert [(z["tier_name"], z["sales_enabled"], z["suggested"]) for z in block["zones"]] == [
        ("Regular", True, True),
        (None, True, False),
        (None, False, True),
    ]
    event_workflows.latest_turn_blocks.return_value = [block]
    assert (await tool.function(e.ctx, event_id=e.event_id))["ok"]
    assert e.ctx.deps.blocks[-1].model_dump(mode="json") == block
    assert (await tool.function(e.ctx, event_id=e.event_id, disabled_zone_codes=["D"]))["error"][
        "code"
    ] == "INVALID_ARGUMENT"
    e.backend.write.assert_not_called()


def test_nearField_usesLowestLevelPerStand():
    zones = {
        "A2": {"stand_code": "A", "level": 2},
        "A5": {"stand_code": "A", "level": 5},
        "B5": {"stand_code": "B", "level": 5},
        "B6": {"stand_code": "B", "level": 6},
        "C": {"stand_code": "C"},
    }
    assert classify_near_field(zones) == {"A2": True, "A5": False, "B5": True, "B6": False}


async def test_startEventPricing_assignsSuggestedTiers_atMyDinh(setup_event):
    e = setup_event
    e.event["price_tiers"] = []
    e.zones[:] = [
        {"id": str(uuid4()), "code": code, "kind": "SEATED"}
        for code in ("A-T2-Z01", "B-T2-Z01", "C-T2-Z01", "D-T2-Z01", "A-T5-Z01", "B-T5-Z01")
    ]
    tool = guarded_tool("start_event_pricing", e.tools["start_event_pricing"])
    assert (
        await tool.function(
            e.ctx,
            event_id=e.event_id,
            tiers=[
                {"name": "VIP 1", "price": 1000000},
                {"name": "VIP 2", "price": 1000000},
                {"name": "NORMAL", "price": 500000},
            ],
        )
    )["ok"]
    original = e.ctx.deps.blocks.pop()
    saved = event_workflows.latest_turn_blocks
    saved.return_value = [original.model_dump(mode="json")]

    assert (
        await tool.function(
            e.ctx,
            event_id=e.event_id,
            zone_rules=[
                {"tier_name": "VIP 1", "near_field": True, "stands": ["A", "B"]},
                {"tier_name": "VIP 2", "near_field": True, "stands": ["C", "D"]},
            ],
            default_tier="NORMAL",
        )
    )["ok"]
    updated = e.ctx.deps.blocks.pop()
    saved.assert_awaited_with(
        e.ctx.deps.conversation_id, matching_block={"type": "EventPricingForm", "event_id": e.event_id}
    )
    assert [z.tier_name for z in original.zones] == [None] * 6
    assert [z.tier_name for z in updated.zones] == ["VIP 1", "VIP 1", "VIP 2", "VIP 2", "NORMAL", "NORMAL"]
    assert all(tier.suggested for tier in updated.tiers)
    assert updated.event_title == e.event["title"]

    saved.return_value = [updated.model_dump(mode="json")]
    assert (await tool.function(e.ctx, event_id=e.event_id, tiers=[{"name": "VIP 1", "price": 1200000}]))["ok"]
    edited = e.ctx.deps.blocks.pop()
    assert edited.zones == updated.zones
    assert edited.tiers == [updated.tiers[0].model_copy(update={"price": 1200000}), *updated.tiers[1:]]

    other_event = updated.model_copy(update={"event_id": uuid4()})
    saved.return_value = [other_event.model_dump(mode="json")]
    form = await event_workflows.build_pricing_form(
        e.backend, UUID(e.event_id), conversation_id=e.ctx.deps.conversation_id
    )
    assert not form.tiers
    assert all(z.tier_name is None for z in form.zones)
    e.backend.write.assert_not_called()


def test_nearField_usesClosestThirdToBoundsCenter_whenNoLevels():
    zones = {
        code: {"bounds": {"x": x, "y": 0, "width": width, "height": 2}}
        for code, x, width in [("A", 0, 20), ("B", 25, 10), ("C", 45, 10), ("D", 55, 10), ("E", 75, 30)]
    }
    assert classify_near_field(zones | {"F": {}}) == {"A": False, "B": False, "C": True, "D": True, "E": False}


async def test_startEventPricing_appliesOrderedAndRules_atMyDinh(setup_event):
    e = setup_event
    e.zones[:] = [
        {
            "id": str(uuid4()),
            "code": f"{stand}{level}-VIP",
            "stand_code": stand,
            "level": level,
            "kind": "STANDING" if stand == "D" else "SEATED",
        }
        for stand in "ABCD"
        for level in (2, 5)
    ]
    tool = guarded_tool("start_event_pricing", e.tools["start_event_pricing"])
    assert (await tool.function(e.ctx, event_id=e.event_id))["ok"]
    result = await tool.function(
        e.ctx,
        event_id=e.event_id,
        tiers=[{"name": "Premium", "price": 1000000}, {"name": "NORMAL", "price": 500000}],
        assignments=[{"zone_code": "B2-VIP", "tier_name": "NORMAL"}],
        zone_rules=[
            {
                "tier_name": "Premium",
                "stands": ["a", "b", "d"],
                "levels": [2],
                "code_contains": "-vip",
                "kind": "SEATED",
            },
            {"tier_name": "Vip", "near_field": True},
        ],
        default_tier="NORMAL",
    )
    assert result["ok"]
    original, updated = e.ctx.deps.blocks
    assert all(zone.tier_name is None for zone in original.zones)
    assert {zone.code: zone.tier_name for zone in updated.zones} == {
        "A2-VIP": "Premium",
        "B2-VIP": "NORMAL",
        "C2-VIP": "Vip",
        "D2-VIP": "Vip",
        **{f"{stand}5-VIP": "NORMAL" for stand in "ABCD"},
    }
    assert all(zone.suggested for zone in updated.zones)
    assert {tier.name: tier.rule_summary for tier in updated.tiers} == {
        "Premium": "Premium · khán đài a, b, d, tầng 2, mã chứa -vip, khu ngồi · 1 khu",
        "Vip": "Vip · gần sân · 2 khu",
        "NORMAL": "NORMAL · các khu còn lại · 4 khu",
    }
    e.backend.write.assert_not_called()


async def test_startEventPricing_defaultFills_onlyUnassignedEnabledZones(setup_event):
    e = setup_event
    e.event["zone_prices"] = [{"zone_id": e.zones[0]["id"], "price_tier_id": e.event["price_tiers"][0]["id"]}]
    e.event["disabled_zone_ids"] = [e.zones[2]["id"]]
    tool = guarded_tool("start_event_pricing", e.tools["start_event_pricing"])
    assert (
        await tool.function(
            e.ctx,
            event_id=e.event_id,
            tiers=[{"name": "NORMAL", "price": 500000}],
            default_tier="NORMAL",
        )
    )["ok"]
    assert [(z.tier_name, z.suggested) for z in e.ctx.deps.blocks[-1].zones] == [
        ("Vip", False),
        ("NORMAL", True),
        (None, False),
    ]


@pytest.mark.parametrize(
    ("args", "detail"),
    [
        ({"zone_rules": [{"tier_name": "Vip"}]}, "thiếu điều kiện"),
        ({"zone_rules": [{"tier_name": "Vip", "stands": ["D"]}]}, "khán đài D"),
        ({"zone_rules": [{"tier_name": "VIP", "code_contains": "A"}]}, "VIP · mã chứa A"),
        ({"default_tier": "NORMAL"}, "NORMAL"),
    ],
)
async def test_startEventPricing_explainsInvalidRuleOrDefault(setup_event, args, detail):
    e = setup_event
    tool = guarded_tool("start_event_pricing", e.tools["start_event_pricing"])
    result = await tool.function(e.ctx, event_id=e.event_id, **args)
    assert result["error"]["code"] == "INVALID_ARGUMENT"
    assert detail in result["error"]["message"]
    assert not e.ctx.deps.blocks


def pricing_draft(e):
    return message(
        pricing_draft={
            "event_id": e.event_id,
            "tiers": [{"name": "Vip", "price": 100}, {"name": "Regular", "price": 200}],
            "zones": [
                {"zone_id": zone["id"], "tier_name": name}
                for zone, name in zip(e.zones, ("Vip", "Regular", None), strict=True)
            ],
        }
    ).pricing_draft


async def test_proposeEventPricing_requiresMatchingDraft_andLocksPublishedSales(setup_event):
    e = setup_event
    tool = guarded_tool("propose_event_pricing", e.tools["propose_event_pricing"])
    assert (await tool.function(e.ctx, event_id=e.event_id))["error"]["code"] == "FORM_REQUIRED"
    e.ctx.deps.pricing_draft = pricing_draft(e)
    assert (await tool.function(e.ctx, event_id=str(uuid4())))["error"]["code"] == "FORM_REQUIRED"
    e.event["status"] = "PUBLISHED"
    assert (await tool.function(e.ctx, event_id=e.event_id))["error"]["code"] == "EVENT_LOCKED"
    e.create.assert_not_called()
    e.backend.write.assert_not_called()


async def test_proposeEventPricing_displaysFullPricing_andCompactsZoneRows(setup_event):
    e = setup_event
    original, disabled = e.zones[0], e.zones[2]
    tier = e.event["price_tiers"][0]
    tier["color"] = "#E4572E"
    e.event["zone_prices"] = [{"zone_id": zone["id"], "price_tier_id": tier["id"]} for zone in (original, disabled)]
    e.event["disabled_zone_ids"] = [disabled["id"]]
    e.zones.extend({"id": str(uuid4()), "code": f"S{i}", "kind": "STANDING", "capacity": i + 1} for i in range(67))
    e.ctx.deps.pricing_draft = message(
        pricing_draft={
            "event_id": e.event_id,
            "tiers": [
                {"name": "Vip", "price": 100},
                {"name": "Regular", "price": 200, "color": "#4EA8DE"},
                {"name": "Unused", "price": 300},
            ],
            "zones": [
                {
                    "zone_id": zone["id"],
                    "tier_name": {original["id"]: "Vip", disabled["id"]: None}.get(zone["id"], "Regular"),
                }
                for zone in e.zones
            ],
        }
    ).pricing_draft
    tool = guarded_tool("propose_event_pricing", e.tools["propose_event_pricing"])
    assert (await tool.function(e.ctx, event_id=e.event_id))["ok"]
    card = e.ctx.deps.blocks[-1]
    pricing = card.display["pricing"]
    assert (pricing["event_id"], pricing["layout_id"]) == (e.event_id, e.layout["id"])
    assert pricing["zones"] == [
        {
            "zone_id": zone["id"],
            "code": zone["code"],
            "tier_name": "Vip" if zone in (original, disabled) else "Regular",
            "sales_enabled": zone != disabled,
        }
        for zone in e.zones
    ]
    tiers = [
        {"name": "Vip", "price": 100, "color": "#E4572E"},
        {"name": "Regular", "price": 200, "color": "#4EA8DE"},
        {"name": "Unused", "price": 300, "color": None},
    ]
    assert pricing["tiers"] == tiers
    assert card.display["summary"]["tiers"] == [
        {**tiers[0], "zone_count": 1, "seat_count": 10},
        {**tiers[1], "zone_count": 68, "seat_count": 2288},
        {**tiers[2], "zone_count": 0, "seat_count": 0},
    ]
    assert [row.label for row in card.rows] == ["Hạng vé 1", "Hạng vé 2", "Gán giá 68 khu"]
    assert {change["field"] for change in card.display["changes"]} == {"price_tiers", "zone_prices"}


@pytest.mark.parametrize("mode", ["success", "step_two_error", "stale"])
async def test_eventPricing_execution_ordersWrites_mapsNewTier_andReportsPartialResult(setup_event, mode):
    e = setup_event
    e.ctx.deps.pricing_draft = pricing_draft(e)
    tool = guarded_tool("propose_event_pricing", e.tools["propose_event_pricing"])
    assert (await tool.function(e.ctx, event_id=e.event_id))["ok"]
    payload = e.create.call_args.kwargs["payload"]
    assert payload["steps"] == ["PRICE_TIERS", "ZONE_PRICES", "ZONE_SALES"]
    assert e.ctx.deps.blocks[0].display["summary"] == {
        "enabled_zones": 2,
        "total_zones": 3,
        "tiers": [
            {"name": "Vip", "price": 100, "color": None, "zone_count": 1, "seat_count": 10},
            {"name": "Regular", "price": 200, "color": None, "zone_count": 1, "seat_count": 10},
        ],
        "estimated_skus": 2,
    }
    e.backend.write.assert_not_called()
    new_id = str(uuid4())

    async def write(operation, **kwargs):
        if operation == "putPriceTiers":
            e.event["price_tiers"].append({"id": new_id, "name": "Regular", "price": 200})
        if operation == "putZonePrices":
            mapping = {row["zone_id"]: row["price_tier_id"] for row in kwargs["body"]}
            assert mapping[e.zones[1]["id"]] == new_id
            if mode == "step_two_error":
                return httpx.Response(409, json={"code": "EVENT_LOCKED"})
        return httpx.Response(200)

    e.backend.write.side_effect = write
    if mode == "stale":
        e.event["price_tiers"][0]["price"] = 300
    outcome = await execution.execute(
        pending.Operation.UPDATE_EVENT_PRICING,
        backend=e.backend,
        payload=payload,
        idempotency_key=uuid4(),
    )
    calls = [call.args[0] for call in e.backend.write.await_args_list]
    if mode == "stale":
        assert outcome == ("FAILED", "STALE_PROPOSAL", {})
        assert calls == []
    elif mode == "step_two_error":
        assert outcome == ("FAILED", "EVENT_LOCKED", {"completed_steps": ["PRICE_TIERS"]})
        assert calls == ["putPriceTiers", "putZonePrices"]
        assert result_blocks(uuid4(), pending.Operation.UPDATE_EVENT_PRICING, outcome)[0].completed_steps == [
            "PRICE_TIERS"
        ]
    else:
        assert calls == ["putPriceTiers", "putZonePrices", "updateZoneSales"]
        assert outcome == ("SUCCEEDED", None, {"completed_steps": payload["steps"]})


async def test_proposeEventPricing_omitsUnchangedSteps(setup_event):
    e = setup_event
    tier = e.event["price_tiers"][0]
    e.event["zone_prices"] = [{"zone_id": zone["id"], "price_tier_id": tier["id"]} for zone in e.zones]
    draft = message(
        pricing_draft={
            "event_id": e.event_id,
            "tiers": [{"name": tier["name"], "price": 200}],
            "zones": [{"zone_id": zone["id"], "tier_name": tier["name"]} for zone in e.zones],
        }
    ).pricing_draft
    e.ctx.deps.pricing_draft = draft
    assert (await e.tools["propose_event_pricing"](e.ctx, draft.event_id))["ok"]
    assert e.create.call_args.kwargs["payload"]["steps"] == ["PRICE_TIERS"]


@pytest.mark.parametrize("missing", [True, False])
async def test_proposePublishEvent_blocksMissingZonePrice_andWarnsWhenPosterMissing(setup_event, missing):
    e = setup_event
    starts = datetime.now(UTC) + timedelta(days=1)
    e.event["showtimes"] = [
        {
            "id": str(uuid4()),
            "seat_layout_id": e.layout["id"],
            "starts_at": starts.isoformat(),
            "sale_closes_at": (starts - timedelta(hours=2)).isoformat(),
            "status": "DRAFT",
        }
    ]
    e.event["zone_prices"] = [
        {"zone_id": zone["id"], "price_tier_id": e.event["price_tiers"][0]["id"]}
        for zone in (e.zones[:2] if missing else e.zones)
    ]
    result = await proposals.propose_publish_event(e.ctx, UUID(e.event_id))
    block = e.ctx.deps.blocks[0].model_dump(mode="json")
    if missing:
        assert result["error"]["code"] == "EVENT_INCOMPLETE"
        assert block["type"] == "PublishCheck"
        prices = next(c for c in block["checks"] if c["key"] == "PRICES")
        assert prices["state"] == "FAIL" and "C" in prices["detail"]
        e.create.assert_not_called()
    else:
        assert result["ok"] and block["type"] == "ConfirmAction"
        assert block["display"]["note"]
        assert next(c for c in block["display"]["checks"] if c["key"] == "POSTER")["state"] == "WARN"
        e.create.assert_awaited_once()
    e.backend.write.assert_not_called()


async def test_proposeEventPricing_rejects_whenFormMatchesCurrentConfig(setup_event):
    e = setup_event
    tier = e.event["price_tiers"][0]
    e.event["zone_prices"] = [{"zone_id": zone["id"], "price_tier_id": tier["id"]} for zone in e.zones]
    draft = message(
        pricing_draft={
            "event_id": e.event_id,
            "tiers": [{"price_tier_id": tier["id"], "name": tier["name"], "price": tier["price"]}],
            "zones": [{"zone_id": zone["id"], "tier_name": tier["name"]} for zone in e.zones],
        }
    ).pricing_draft
    e.ctx.deps.pricing_draft = draft
    result = await e.tools["propose_event_pricing"](e.ctx, draft.event_id)
    assert not result["ok"]
    assert e.create.call_count == 0


def test_actionResult_carriesEventId_onlyWhenSucceeded():
    event_id = str(uuid4())
    ok_block = result_blocks(uuid4(), pending.Operation.CREATE_EVENT, ("SUCCEEDED", None, {"event_id": event_id}))[0]
    assert ok_block.model_dump(mode="json")["event_id"] == event_id
    failed = result_blocks(uuid4(), pending.Operation.CREATE_EVENT, ("FAILED", "VALIDATION_ERROR", {}))[0]
    assert "event_id" not in failed.model_dump(mode="json")


@pytest.mark.parametrize(
    "tool_name,draft_kind,proposal",
    [
        ("start_new_venue", "venue", "propose_seat_layout"),
        ("start_new_event", "event", "propose_create_event"),
        ("start_new_showtime", "showtime", "propose_create_showtime"),
        ("start_event_pricing", "pricing", "propose_event_pricing"),
    ],
)
async def test_startForm_returnsFormSubmitted_whenMatchingDraftPresent(setup_event, tool_name, draft_kind, proposal):
    e = setup_event
    request = message(
        **{
            f"{draft_kind}_draft": {
                "venue": {
                    "name": "Sân mới",
                    "address": "123 Đường A",
                    "city": "Pleiku",
                    "layout_name": "Sơ đồ",
                    "layout_type": "FOOTBALL",
                },
                "event": EVENT,
                "showtime": {"event_id": e.event_id, **TIMES},
                "pricing": {"event_id": e.event_id, "tiers": [], "zones": []},
            }[draft_kind]
        }
    )
    draft_field = f"{draft_kind}_draft"
    setattr(e.ctx.deps, draft_field, getattr(request, draft_field))
    args = {"event_id": e.event_id} if draft_kind in {"showtime", "pricing"} else {}
    result = await guarded_tool(tool_name, e.tools[tool_name]).function(e.ctx, **args)
    assert result["ok"] is False
    assert result["error"] == {
        "code": "FORM_SUBMITTED",
        "retryable": False,
        "message": f"Admin đã gửi form, gọi {proposal}",
    }
    assert not e.ctx.deps.blocks
    e.backend.read.assert_not_awaited()


async def run_event_hook(e, operation):
    return await get_spec(operation).after_success(
        backend=e.backend,
        conversation_id=e.ctx.deps.conversation_id,
        result={"event_id": e.event_id} if operation == pending.Operation.CREATE_EVENT else {},
        **(
            {}
            if operation == pending.Operation.CREATE_EVENT
            else {
                "context": (
                    {
                        "operation": operation,
                        "actor_id": e.ctx.deps.principal.user_id,
                        "payload": {"path": {"event_id": e.event_id}},
                    },
                    [],
                )
            }
        ),
    )


async def test_afterCreateEvent_opensBlankShowtimeForm_withStepNotice(setup_event):
    e = setup_event
    (block,), notices = await run_event_hook(e, pending.Operation.CREATE_EVENT)
    assert block.type == "ShowtimeDraftForm"
    assert block.event_id == UUID(e.event_id)
    assert block.prefill.model_dump() == {}
    assert notices == [{"level": "INFO", "text": "Bước 2/4: thêm suất diễn"}]
    e.known.assert_not_awaited()
    e.create.assert_not_awaited()
    e.backend.write.assert_not_awaited()


@pytest.mark.parametrize("operation", [pending.Operation.CREATE_SHOWTIME, pending.Operation.UPDATE_EVENT_PRICING])
@pytest.mark.parametrize("state", ["missing_prices", "missing_showtime", "ready", "published"])
async def test_afterShowtimeOrPricing_opensNextStep_withoutWritingToBackend(setup_event, operation, state):
    e = setup_event
    if state != "missing_prices":
        e.event["zone_prices"] = [
            {"zone_id": zone["id"], "price_tier_id": e.event["price_tiers"][0]["id"]} for zone in e.zones
        ]
    if state in {"ready", "published"}:
        start = datetime.now(UTC) + timedelta(days=1)
        e.event["showtimes"] = [
            {
                "id": str(uuid4()),
                "seat_layout_id": e.layout["id"],
                "starts_at": start.isoformat(),
                "sale_closes_at": (start - timedelta(hours=2)).isoformat(),
                "status": "DRAFT",
            }
        ]
    if state == "published":
        e.event["status"] = "PUBLISHED"

    result = await run_event_hook(e, operation)
    if state == "published":
        assert result is None
    else:
        (block,), notices = result
        assert not notices
        if state == "ready":
            assert block.type == "ConfirmAction" and block.operation == pending.Operation.PUBLISH_EVENT
            manual = await proposals.propose_publish_event(e.ctx, UUID(e.event_id))
            assert manual["ok"]
            assert block.display == e.ctx.deps.blocks[-1].display
            auto, explicit = (call.kwargs for call in e.create.await_args_list)
            assert auto == explicit | {"turn_id": None, "expires_at": auto["expires_at"]}
            assert auto["role"] == Role.ADMIN
            assert auto["payload"] == {"path": {"event_id": e.event_id}, "body": None}
        else:
            expected = (
                "EventPricingForm"
                if state == "missing_prices" and operation == pending.Operation.CREATE_SHOWTIME
                else "PublishCheck"
            )
            assert block.type == expected and block.event_id == UUID(e.event_id)
    if state != "ready":
        e.create.assert_not_awaited()
    e.backend.write.assert_not_awaited()


@pytest.mark.parametrize(
    "operation",
    [pending.Operation.CREATE_EVENT, pending.Operation.CREATE_SHOWTIME, pending.Operation.UPDATE_EVENT_PRICING],
)
async def test_eventSuccessHooks_areSkipped_whenWorkflowsDisabled(setup_event, monkeypatch, operation):
    e = setup_event
    monkeypatch.setenv("AGENT_ADMIN_WORKFLOWS_ENABLED", "false")
    get_settings.cache_clear()
    assert await run_event_hook(e, operation) is None
    e.backend.read.assert_not_awaited()
    e.create.assert_not_awaited()


async def test_saveCreateEvent_keepsSuccess_whenBuildingNextFormFails(setup_event, monkeypatch):
    e = setup_event
    build = AsyncMock(side_effect=base.ToolError("BACKEND_UNAVAILABLE"))
    monkeypatch.setattr(event_workflows, "build_showtime_form", build)
    action_id, result_turn = uuid4(), uuid4()
    conn = AsyncMock()
    conn.scalar.side_effect = [action_id, 0, result_turn]

    @asynccontextmanager
    async def transaction():
        yield conn

    monkeypatch.setattr(execution, "transaction", transaction)
    row = {"operation": pending.Operation.CREATE_EVENT, "conversation_id": e.ctx.deps.conversation_id}
    outcome = ("SUCCEEDED", None, {"event_id": e.event_id})
    assert await execution.save(action_id, row, outcome, expected="RUNNING", backend=e.backend) == outcome
    build.assert_awaited_once_with(e.backend, UUID(e.event_id))
    saved = conn.execute.await_args.args[0].compile().params
    assert saved["state"] == "COMPLETED"
    (block,) = saved["final_text_and_blocks"]["blocks"]
    assert (block["type"], block["status"], block["message"]) == (
        "ActionResult",
        "SUCCEEDED",
        "Đã tạo sự kiện (bản nháp).",
    )


@pytest.mark.parametrize(
    "operation,message",
    [
        (pending.Operation.CREATE_SHOWTIME, "Đã thêm suất diễn."),
        (pending.Operation.UPDATE_EVENT_PRICING, "Đã lưu hạng vé và giá."),
        (pending.Operation.PUBLISH_EVENT, "Đã công bố sự kiện."),
    ],
)
def test_eventActionResult_hasStepMessage(operation, message):
    assert result_blocks(uuid4(), operation, ("SUCCEEDED", None, {}))[0].message == message
    assert get_spec(pending.Operation.PUBLISH_EVENT).after_success is None


def test_nearField_derivesStandAndLevel_fromZoneCode_whenApiOmitsThem():
    # API sơ đồ thật chỉ trả id/code/label/kind/capacity (Mỹ Đình: A/B có T2 và T5, C/D chỉ T2).
    from vingo_agent.tools.pricing_rules import ZoneRule, classify_near_field

    codes = ["A-T2-Z01", "A-T2-Z05-VIP", "A-T5-Z01", "B-T2-Z01", "B-T5-Z09", "C-T2-Z01", "D-T2-Z11"]
    zones = {code: {"code": code, "kind": "SEATED"} for code in codes}
    near = classify_near_field(zones)
    assert {code for code, value in near.items() if value} == {
        "A-T2-Z01",
        "A-T2-Z05-VIP",
        "B-T2-Z01",
        "C-T2-Z01",
        "D-T2-Z11",
    }
    assert ZoneRule(tier_name="VIP", stands=["a"], levels=[5]).matches(zones["A-T5-Z01"], near["A-T5-Z01"])
    assert not ZoneRule(tier_name="VIP", stands=["B"]).matches(zones["A-T2-Z01"], near["A-T2-Z01"])
