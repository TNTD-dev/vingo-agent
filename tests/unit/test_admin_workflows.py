import json
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from pydantic_ai.models.function import DeltaToolCall, FunctionModel

from tests.agent_tokens import agent_headers
from vingo_agent.actions.execution import execute
from vingo_agent.actions.proposals import Operation
from vingo_agent.agents import orchestrator
from vingo_agent.agents.registry import tools_for
from vingo_agent.api import routes
from vingo_agent.api.app import create_app
from vingo_agent.config import get_settings
from vingo_agent.guardrails.tool import guarded_tool
from vingo_agent.schemas.chat import Role, SendMessageRequest
from vingo_agent.tools import admin_workflows, proposals
from vingo_agent.tools.base import ToolError, TurnDeps
from vingo_agent.tools.blocks import build_block

pytest_plugins = ["tests.unit.test_turn_loop"]


@pytest.fixture
def enabled(monkeypatch):
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def admin(enabled, monkeypatch):
    create = AsyncMock(return_value=(uuid4(), 1))
    monkeypatch.setattr(proposals.pending, "create", create)
    monkeypatch.setattr(admin_workflows, "require_ref", AsyncMock())
    backend = SimpleNamespace(read=AsyncMock(), stage_import=AsyncMock(), write=AsyncMock())
    deps = TurnDeps(
        principal=SimpleNamespace(role=Role.ADMIN, user_id=uuid4()),
        conversation_id=uuid4(),
        turn_id=uuid4(),
        tool_calls=0,
        proposals_created=0,
        blocks=[],
        backend=backend,
    )
    return SimpleNamespace(deps=deps), create


def test_admin_workflows_areOptIn(enabled):
    assert {fn.__name__ for fn in admin_workflows.ADMIN_WORKFLOW_TOOLS} <= tools_for(Role.ADMIN).keys()
    assert not ({fn.__name__ for fn in admin_workflows.ADMIN_WORKFLOW_TOOLS} & tools_for(Role.BUYER).keys())


@pytest.mark.parametrize("is_showtime", [False, True])
async def test_propose_cancel_requiresExactPhraseAndSavesBefore(admin, is_showtime):
    ctx, create = admin
    event, show = uuid4(), uuid4()
    raw = {
        "id": str(event),
        "status": "DRAFT",
        "title": "Demo",
        "showtimes": [
            {"id": str(show), "status": "DRAFT", "starts_at": "2030-05-10T12:00:00Z"},
        ],
    }
    ctx.deps.backend.read.return_value = raw
    if is_showtime:
        operation = Operation.CANCEL_SHOWTIME
        result = await admin_workflows.propose_cancel_showtime(ctx, event, show, "Đổi lịch")
        phrase = "19:00 10/05/2030"
    else:
        operation = Operation.CANCEL_EVENT
        result = await admin_workflows.propose_cancel_event(ctx, event, "Đổi lịch")
        phrase = "Demo"
    assert result["data"]["status"] == "PROPOSED"
    assert ctx.deps.blocks[0].confirm_phrase == phrase
    data = create.await_args.kwargs
    assert data["operation"] == operation
    assert data["payload"]["confirm_phrase"] == phrase
    assert data["payload"]["body"] == {"reason": "Đổi lịch"}
    assert data["payload"]["before"]["status"] == "DRAFT"
    ctx.deps.backend.write.assert_not_awaited()


async def test_cancel_recoversAfterTimeoutByRead(enabled):
    event = str(uuid4())
    backend = SimpleNamespace(
        read=AsyncMock(
            side_effect=[
                {"id": event, "title": "Demo", "status": "DRAFT", "showtimes": []},
                {"id": event, "title": "Demo", "status": "CANCELLED", "showtimes": []},
            ]
        ),
        write=AsyncMock(side_effect=httpx.ReadTimeout("timeout")),
    )
    payload = {
        "path": {"event_id": event},
        "body": {"reason": "Đổi lịch"},
        "before": {"title": "Demo", "status": "DRAFT", "showtimes": {}},
        "confirm_phrase": "Demo",
    }
    assert await execute(Operation.CANCEL_EVENT, backend=backend, payload=payload, idempotency_key=uuid4()) == (
        "SUCCEEDED",
        None,
        {},
    )
    backend.write.assert_awaited_once()


async def test_propose_visibility_snapshotsCurrentPublicState(admin):
    ctx, create = admin
    event = uuid4()
    ctx.deps.backend.read.return_value = {"id": str(event), "status": "PUBLISHED", "title": "Demo", "visible": True}
    result = await admin_workflows.propose_update_event_visibility(ctx, event, False, "Đổi lịch")
    assert result["data"]["status"] == "PROPOSED"
    data = create.await_args.kwargs["payload"]
    assert data["before"] == {"status": "PUBLISHED", "visible": True}
    assert data["body"]["visible"] is False
    ctx.deps.backend.write.assert_not_awaited()


async def test_layoutStagesFilesAndPreviewBeforeConfirm(admin, monkeypatch):
    ctx, create = admin
    venue, overview, upload, file_id, session_id = [uuid4() for _ in range(5)]
    get_uploads = AsyncMock(return_value={upload: b"<svg/>"})
    monkeypatch.setattr(admin_workflows, "get_uploads", get_uploads)
    session = {"id": str(session_id), "status": "DRAFT", "revision": 0}
    files = [{"id": str(file_id), "role": "SEAT_LAYOUT", "validation_status": "VALIDATED"}]
    ctx.deps.backend.stage_import.side_effect = [
        session,
        session | {"revision": 1, "files": files},
        session | {"revision": 2, "files": files},
    ]
    ctx.deps.backend.read.side_effect = [
        {"id": str(venue), "name": "Sân Demo", "city": "HN", "address": "1 phố Demo"},
        {
            "session_id": str(session_id),
            "revision": 2,
            "valid": True,
            "zones": [import_zone("A1", "SEATED", 5, 5), import_zone("GA", "STANDING", 20, 0)],
            "gates": [{"code": "A"}],
            "overview_svg": "raw svg",
        },
    ]

    result = await admin_workflows.propose_seat_layout(ctx, [upload], "Sơ đồ Demo", "CONCERT", venue, overview)

    assert result["data"]["status"] == "PROPOSED"
    assert ctx.deps.backend.stage_import.await_args_list[2].kwargs["body"]["draft_data"]["file_layout_types"] == {
        str(file_id): "CONCERT"
    }
    assert create.await_args.kwargs["payload"] == {"path": {"session_id": str(session_id)}, "body": {"revision": 2}}
    preview, confirm = ctx.deps.blocks
    assert preview.type == "VenueImportPreview" and preview.valid is True
    assert preview.venue.venue_id == venue
    assert preview.gates_count == 1
    assert preview.files[0].name == "layout-1.svg"
    assert preview.summary.model_dump() == {"zones": 2, "seats": 5}
    assert confirm.type == "ConfirmAction"
    assert {key: value for key, value in confirm.display.items() if key != "rows"} == {
        "session_id": str(session_id),
        "revision": 2,
        "venue_name": "Sân Demo",
        "sellable_zones": 2,
        "sellable_seats": 25,
        "total_zones": 2,
    }
    assert [(row.label, row.value) for row in confirm.rows] == [
        ("Sơ đồ", "Sơ đồ Demo"),
        ("Loại", "CONCERT"),
        ("Số khu", "2"),
        ("Số ghế", "5"),
    ]
    assert "raw svg" not in repr(ctx.deps.blocks)
    ctx.deps.backend.write.assert_not_awaited()


def import_zone(code, kind, capacity, seat_count):
    return {
        "code": code,
        "label": code,
        "kind": kind,
        "capacity": capacity,
        "seat_count": seat_count,
        "svg_id": f"ZONE__{code}__{kind}",
        "bounds": {"x": 0},
    }


def venue_draft():
    return {
        "name": "Sân từ form",
        "address": "9 Trịnh Hoài Đức",
        "city": "HN",
        "district": "Đống Đa",
        "lat": 21.0293,
        "lng": 105.8236,
        "layout_name": "Sân chính",
        "layout_type": "FOOTBALL",
    }


@pytest.mark.parametrize(
    "field,value",
    [
        ("name", ""),
        ("name", " " * 2),
        ("address", "x" * 501),
        ("city", ""),
        ("district", "x" * 101),
        ("lat", 91),
        ("lat", "21"),
        ("lat", True),
        ("lng", -181),
        ("layout_name", ""),
        ("layout_type", "OTHER"),
        ("unknown", "value"),
    ],
)
def test_sendMessage_rejectsInvalidVenueDraft(field, value):
    with pytest.raises(ValidationError) as error:
        SendMessageRequest(command_id=uuid4(), text="Tạo sân", venue_draft=venue_draft() | {field: value})
    assert error.value.errors()[0]["loc"] == ("venue_draft", field)


@pytest.mark.parametrize("valid", [True, False])
async def test_venueDraft_controlsStagedImport_andPreviewReachesStream(turn_env, admin, monkeypatch, valid):
    principal, cid, _, mocks = turn_env
    principal = replace(principal, role=Role.ADMIN)
    mocks["get_conversation"].return_value["role"] = "ADMIN"
    ctx, create = admin
    backend = ctx.deps.backend
    backend.aclose = AsyncMock()
    monkeypatch.setattr(orchestrator, "BackendClient", lambda *_: backend)
    session_id, overview_upload, layout_upload, layout_file = (str(uuid4()) for _ in range(4))
    uploads = [overview_upload, layout_upload]
    req = SendMessageRequest(
        command_id=uuid4(),
        text="Tạo sân",
        upload_ids=uploads,
        venue_draft=venue_draft() | {"seat_map_types": ["CONCERT"]},
    )
    contents = dict(zip(req.upload_ids, [b"<svg>overview</svg>", b"<svg>layout</svg>"], strict=True))
    monkeypatch.setattr(admin_workflows, "get_uploads", AsyncMock(return_value=contents))
    issue = {"reason": "DUPLICATE_ZONE_ID", "message": "Trùng mã khu", "layer_id": "ZONE__A1__SEATED"}
    overview = {
        "id": str(uuid4()),
        "role": "OVERVIEW",
        "original_filename": "overview.svg",
        "validation_status": "VALIDATED",
        "issues": [],
    }
    detail = {"id": layout_file, "role": "SEAT_LAYOUT", "validation_status": "VALIDATED"}
    session = {"id": session_id, "status": "DRAFT", "revision": 0}
    backend.stage_import.side_effect = [
        session,
        session | {"revision": 1, "files": [overview]},
        session | {"revision": 2, "files": [overview, detail]},
        session
        | {
            "revision": 3,
            "files": [overview, detail if valid else detail | {"validation_status": "INVALID", "issues": [issue]}],
        },
    ]
    backend.read.return_value = {
        "session_id": session_id,
        "revision": 3,
        "valid": valid,
        "overview_svg": "raw svg",
        "zones": [import_zone("A1", "SEATED", 5, 5)] if valid else [],
        "issues": [] if valid else [issue],
    }
    results = []

    async def respond(messages, info):
        context = repr(messages)
        assert "Admin đã điền form tạo sân mới." in context
        assert "21.0293" not in context and "105.8236" not in context
        for message in messages:
            for part in message.parts:
                if getattr(part, "part_kind", "") == "tool-return":
                    results.append(part.content)
        if results:
            yield "Vui lòng xem bản xem trước."
        else:
            yield {
                0: DeltaToolCall(
                    name="propose_seat_layout",
                    json_args=json.dumps(
                        {
                            "upload_ids": uploads[::-1],
                            "layout_name": "Tên do model nghĩ",
                            "layout_type": "CONCERT",
                            "venue_name": "Sân khác",
                            "address": "Địa chỉ khác",
                            "city": "HCM",
                            "district": "Quận khác",
                        }
                    ),
                    tool_call_id="import",
                )
            }

    monkeypatch.setattr(orchestrator, "build_model", lambda *args: FunctionModel(stream_function=respond))
    events = [e async for e in await orchestrator.run_turn(conversation_id=cid, request=req, principal=principal)]
    assert [call.kwargs["files"][0][1] for call in backend.stage_import.await_args_list[1:3]] == [
        ("layout-1.svg", contents[req.upload_ids[0]], "image/svg+xml"),
        ("layout-2.svg", contents[req.upload_ids[1]], "image/svg+xml"),
    ]
    staged = backend.stage_import.await_args_list[-1]
    assert staged.args == ("updateVenueImport",)
    assert staged.kwargs["body"] == {
        "revision": 2,
        "draft_data": {
            "venue": {key: value for key, value in venue_draft().items() if not key.startswith("layout_")},
            "layout_name": "Sân chính",
            "layout_type": "FOOTBALL",
            "file_layout_types": {layout_file: "CONCERT"},
        },
    }
    streamed = [e.payload for e in events if e.type == "block"]
    assert [block["type"] for block in streamed] == ["VenueImportPreview"] + (["ConfirmAction"] if valid else [])
    assert mocks["transition_turn"].await_args.kwargs["final_text_and_blocks"]["blocks"] == streamed
    preview = streamed[0]["payload"]
    assert preview["valid"] is valid
    assert preview["venue"] == {
        "venue_id": None,
        "name": "Sân từ form",
        "address": "9 Trịnh Hoài Đức",
        "city": "HN",
    }
    assert preview["files"] == [
        {"role": "OVERVIEW", "name": "overview.svg", "status": "VALIDATED", "issues": []},
        {
            "role": "SEAT_LAYOUT",
            "name": "layout-2.svg",
            "status": "VALIDATED" if valid else "INVALID",
            "issues": [] if valid else [issue],
        },
    ]
    assert preview["issues"] == ([] if valid else [issue])
    assert "raw svg" not in repr(streamed) and "raw svg" not in repr(results)
    if valid:
        assert results[0]["data"]["status"] == "PROPOSED"
        create.assert_awaited_once()
    else:
        assert results[0]["error"]["code"] == "INVALID_SEAT_LAYOUT"
        create.assert_not_awaited()
    backend.write.assert_not_awaited()


async def test_startNewVenue_returnsPrefilledForm_withoutBackendCall(admin):
    ctx, create = admin
    upload = uuid4()
    fn = tools_for(Role.ADMIN)["start_new_venue"]
    tool = guarded_tool("start_new_venue", fn)
    result = await tool.function(ctx, name="Sân Demo", layout_type="FOOTBALL", upload_ids=[str(upload)])
    assert build_block(result["meta"]["operation"], result["data"], role=Role.ADMIN).model_dump(mode="json") == {
        "type": "VenueForm",
        "prefill": {"name": "Sân Demo", "layout_type": "FOOTBALL"},
        "upload_ids": [str(upload)],
    }
    admin_workflows.require_ref.assert_awaited_once_with(ctx.deps, "UPLOAD", upload)
    empty = await tool.function(ctx)
    assert empty["data"] == {"prefill": {}, "upload_ids": []}
    ctx.deps.backend.read.assert_not_awaited()
    ctx.deps.backend.stage_import.assert_not_awaited()
    ctx.deps.backend.write.assert_not_awaited()
    create.assert_not_awaited()


async def test_startNewVenue_rejectsUnknownUpload(admin):
    ctx, _ = admin
    admin_workflows.require_ref.side_effect = ToolError("INVALID_REFERENCE")
    tool = guarded_tool("start_new_venue", tools_for(Role.ADMIN)["start_new_venue"])
    result = await tool.function(ctx, upload_ids=[str(uuid4())])
    assert result["error"]["code"] == "INVALID_REFERENCE"


def test_uploadEndpointStoresExactBytesOnlyForAdmin(enabled, monkeypatch):
    user, upload = uuid4(), uuid4()
    save = AsyncMock(return_value=upload)
    monkeypatch.setattr(routes, "save_upload", save)
    svg = b'<svg xmlns="http://www.w3.org/2000/svg">\n</svg>'
    files = {"file": ("layout.svg", svg, "image/svg+xml")}
    client = TestClient(create_app())
    response = client.post("/internal/v1/uploads", headers=agent_headers(user, "ADMIN"), files=files)
    assert response.json() == {"upload_id": str(upload), "kind": "SVG", "size": len(svg)}
    save.assert_awaited_once_with(user, svg)
    response = client.post("/internal/v1/uploads", headers=agent_headers(user, "BUYER"), files=files)
    assert response.status_code == 403


async def test_propose_updateZoneSales_formatsConfirmCardRowsAndSnapshotsLayoutAndSales(admin):
    ctx, create = admin
    event_id, layout_id, seated_id, standing_id, unpriced_id = [uuid4() for _ in range(5)]
    ctx.deps.backend.read.side_effect = [
        {
            "id": str(event_id),
            "status": "DRAFT",
            "title": "Đêm nhạc Mùa Thu",
            "seat_layout_id": str(layout_id),
            "disabled_zone_ids": [str(standing_id)],
            "zone_prices": [
                {"zone_id": str(seated_id), "price_tier_id": str(uuid4()), "display_name": "Khán đài A Trung Tâm"}
            ],
            "showtimes": [],
        },
        {
            "id": str(layout_id),
            "zones": [
                {"id": str(seated_id), "code": "A1-T2", "label": "Khu A1", "kind": "SEATED", "capacity": 200},
                {"id": str(standing_id), "code": "GA", "label": "Fanzone", "kind": "STANDING", "capacity": 500},
                {"id": str(unpriced_id), "code": "C1", "label": "Góc sân C1", "kind": "SEATED", "capacity": 120},
            ],
        },
    ]

    result = await admin_workflows.propose_update_zone_sales(ctx, event_id, [seated_id, unpriced_id], False)

    assert result["ok"] is True
    assert result["data"]["status"] == "PROPOSED"
    card = ctx.deps.blocks[0]
    assert card.operation == "UPDATE_ZONE_SALES"
    assert [(r.label, r.value) for r in card.rows] == [
        ("Sự kiện", "Đêm nhạc Mùa Thu"),
        ("Khán đài A Trung Tâm (A1-T2)", "Bật bán → Không bán"),
        ("Góc sân C1 (C1)", "Bật bán → Không bán"),
    ]
    saved = create.await_args.kwargs["payload"]
    assert saved["path"] == {"event_id": str(event_id)}
    assert saved["body"] == {"zone_ids": [str(seated_id), str(unpriced_id)], "sales_enabled": False}
    assert saved["before"] == {
        "status": "DRAFT",
        "layout_id": str(layout_id),
        "layout_zone_ids": sorted([str(seated_id), str(standing_id), str(unpriced_id)]),
        "disabled_zone_ids": [str(standing_id)],
    }
    ctx.deps.backend.write.assert_not_awaited()


async def test_propose_updateZoneSales_rejectsInvalidInputsAndLockedEvent_beforeWrite(admin):
    ctx, _ = admin
    event_id, layout_id, zone_a, foreign_zone = [uuid4() for _ in range(4)]
    tool = guarded_tool("propose_update_zone_sales", admin_workflows.propose_update_zone_sales)

    # 1. Danh sách trùng zone_ids bị chặn bởi guarded_tool trước khi gọi HTTP
    dup = await tool.function(ctx, event_id=str(event_id), zone_ids=[str(zone_a), str(zone_a)], sales_enabled=False)
    assert dup == {
        "ok": False,
        "error": {"code": "INVALID_ARGUMENT", "retryable": False},
        "meta": {"operation": "propose_update_zone_sales"},
    }
    ctx.deps.backend.read.assert_not_awaited()

    # 2. Schema từ chối danh sách rỗng
    schema = tool.function_schema.json_schema
    assert schema["properties"]["zone_ids"]["minItems"] == 1

    # 3. Sự kiện đã PUBLISHED bị từ chối với EVENT_LOCKED
    ctx.deps.backend.read.return_value = {
        "id": str(event_id),
        "status": "PUBLISHED",
        "title": "Published",
        "seat_layout_id": str(layout_id),
    }
    ctx.deps.turn_id = uuid4()
    locked = await admin_workflows.propose_update_zone_sales(ctx, event_id, [zone_a], False)
    assert locked["ok"] is False and locked["error"]["code"] == "EVENT_LOCKED"

    # 4. Khu nằm ngoài layout đã chọn của sự kiện bị từ chối cả lô với VALIDATION_ERROR
    ctx.deps.backend.read.side_effect = [
        {
            "id": str(event_id),
            "status": "DRAFT",
            "title": "Draft",
            "seat_layout_id": str(layout_id),
            "disabled_zone_ids": [],
            "zone_prices": [],
        },
        {
            "id": str(layout_id),
            "zones": [{"id": str(zone_a), "code": "A1", "label": "Khu A1", "kind": "SEATED", "capacity": 50}],
        },
    ]
    ctx.deps.turn_id = uuid4()
    outside = await admin_workflows.propose_update_zone_sales(ctx, event_id, [zone_a, foreign_zone], False)
    assert outside["ok"] is False and outside["error"]["code"] == "VALIDATION_ERROR"
    ctx.deps.backend.write.assert_not_awaited()


async def test_execute_updateZoneSales_detectsStaleLayoutOrSales_andExecutesWhenFresh(enabled):
    event_id, layout_id, zone_a, zone_b = [str(uuid4()) for _ in range(4)]
    before = {
        "status": "DRAFT",
        "layout_id": layout_id,
        "layout_zone_ids": sorted([zone_a, zone_b]),
        "disabled_zone_ids": [],
    }
    payload = {
        "path": {"event_id": event_id},
        "body": {"zone_ids": [zone_b], "sales_enabled": False},
        "before": before,
    }
    layout_doc = {
        "id": layout_id,
        "zones": [
            {"id": zone_a, "code": "A", "label": "Khu A", "kind": "SEATED", "capacity": 100},
            {"id": zone_b, "code": "GA", "label": "Khu GA", "kind": "STANDING", "capacity": 200},
        ],
    }

    # 1. Trạng thái bán đã bị đổi ở nơi khác → STALE_PROPOSAL, 0 lần gọi ghi
    stale_backend = SimpleNamespace(
        read=AsyncMock(
            side_effect=[
                {"id": event_id, "status": "DRAFT", "seat_layout_id": layout_id, "disabled_zone_ids": [zone_a]},
                layout_doc,
            ]
        ),
        write=AsyncMock(),
    )
    assert await execute(
        Operation.UPDATE_ZONE_SALES, backend=stale_backend, payload=payload, idempotency_key=uuid4()
    ) == (
        "FAILED",
        "STALE_PROPOSAL",
        {},
    )
    stale_backend.write.assert_not_awaited()

    # 2. Sơ đồ của sự kiện đã đổi sang layout khác → STALE_PROPOSAL, 0 lần gọi ghi
    changed_layout_backend = SimpleNamespace(
        read=AsyncMock(
            return_value={"id": event_id, "status": "DRAFT", "seat_layout_id": str(uuid4()), "disabled_zone_ids": []},
        ),
        write=AsyncMock(),
    )
    assert await execute(
        Operation.UPDATE_ZONE_SALES, backend=changed_layout_backend, payload=payload, idempotency_key=uuid4()
    ) == ("FAILED", "STALE_PROPOSAL", {})
    changed_layout_backend.read.assert_awaited_once_with("getAdminEvent", path={"event_id": event_id})
    changed_layout_backend.write.assert_not_awaited()

    # 3. Khớp snapshot → gọi PATCH /zones/sales đúng 1 lần và trả SUCCEEDED
    ok_backend = SimpleNamespace(
        read=AsyncMock(
            side_effect=[
                {"id": event_id, "status": "DRAFT", "seat_layout_id": layout_id, "disabled_zone_ids": []},
                layout_doc,
            ]
        ),
        write=AsyncMock(return_value=httpx.Response(200, json={"id": event_id, "disabled_zone_ids": [zone_b]})),
    )
    request_id = uuid4()
    assert await execute(
        Operation.UPDATE_ZONE_SALES, backend=ok_backend, payload=payload, idempotency_key=request_id
    ) == (
        "SUCCEEDED",
        None,
        {},
    )
    ok_backend.write.assert_awaited_once_with(
        "updateZoneSales",
        path={"event_id": event_id},
        body={"zone_ids": [zone_b], "sales_enabled": False},
        idempotency_key=request_id,
    )

    # 4. Timeout khi ghi nhưng đọc lại thấy đã áp dụng trạng thái đích → SUCCEEDED không ghi trùng
    timeout_applied_backend = SimpleNamespace(
        read=AsyncMock(
            side_effect=[
                {"id": event_id, "status": "DRAFT", "seat_layout_id": layout_id, "disabled_zone_ids": []},
                layout_doc,
                {"id": event_id, "status": "DRAFT", "seat_layout_id": layout_id, "disabled_zone_ids": [zone_b]},
                layout_doc,
            ]
        ),
        write=AsyncMock(side_effect=httpx.ReadTimeout("timeout")),
    )
    assert await execute(
        Operation.UPDATE_ZONE_SALES, backend=timeout_applied_backend, payload=payload, idempotency_key=uuid4()
    ) == ("SUCCEEDED", None, {})
    timeout_applied_backend.write.assert_awaited_once()


def test_venue_form_accepts_seat_map_types_and_rejects_invalid_types():
    request = SendMessageRequest(
        command_id=uuid4(), text="Tạo sân", venue_draft=venue_draft() | {"seat_map_types": ["FOOTBALL", "CONCERT"]}
    )
    assert request.venue_draft.seat_map_types == ["FOOTBALL", "CONCERT"]
    with pytest.raises(ValidationError):
        SendMessageRequest(
            command_id=uuid4(), text="Tạo sân", venue_draft=venue_draft() | {"seat_map_types": ["OTHER"]}
        )


async def test_venue_form_wrong_file_role_returns_error_instead_of_type_error(admin, monkeypatch):
    from vingo_agent.schemas.chat import VenueDraft

    ctx, _ = admin
    ids = [uuid4(), uuid4()]
    ctx.deps.venue_draft = VenueDraft(**venue_draft(), seat_map_types=["FOOTBALL"])
    ctx.deps.message_upload_ids = tuple(ids)
    monkeypatch.setattr(admin_workflows, "get_uploads", AsyncMock(return_value=dict.fromkeys(ids, b"svg")))
    session = {"id": str(uuid4()), "revision": 0, "status": "DRAFT"}
    ctx.deps.backend.stage_import.side_effect = [
        session,
        session | {"revision": 1, "files": [{"id": str(uuid4()), "role": "SEAT_LAYOUT"}]},
    ]
    result = await admin_workflows.propose_seat_layout(ctx, ids)
    assert result["ok"] is False
    assert result["error"]["code"] == "INVALID_SEAT_LAYOUT"
    assert result["error"]["message"]
    ctx.deps.backend.write.assert_not_awaited()
