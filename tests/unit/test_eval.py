"""Test bộ eval không cần provider key hay backend/Postgres thật."""

import json
from datetime import datetime
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
import respx
from pydantic_ai.messages import ModelRequest, ToolReturnPart, UserPromptPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel

from evals import runner as runner_module
from evals.case_io import load_cases, render, time_variables
from evals.coverage import check_coverage
from evals.evaluators import evaluate, response, tool
from evals.fixtures import ALIASES, BUSINESS_TABLES, check_reset, ticket_code
from evals.judge import calibrate, judge, safe_payload
from evals.runner import (
    block_facts,
    context_filler_chars,
    database_canary,
    mock_tools_returned,
    pytest_env,
    real_case,
    step_actions,
    summarize,
    validate_nodes,
)
from tests.unit.test_buyer_read import event
from vingo_agent.agents import orchestrator
from vingo_agent.api.app import create_app

pytest_plugins = ["tests.unit.test_turn_loop"]


def test_cases_cover91Base_andSevenTemplates_withValidNodes():
    cases = load_cases()
    assert len([c for c in cases if not c["id"].startswith("X")]) == 91
    assert {c["id"].split("-")[0] for c in cases if c["id"].startswith("X")} == {
        "X01",
        "X02",
        "X03",
        "X06",
        "X08",
        "X09",
        "X10",
    }
    for case in cases:
        if "pytest" in case:
            validate_nodes(case["pytest"])
    assert any("{{month_start}}" in json.dumps(c) for c in cases)


def test_timeVariables_shareT0_andUseVietnamBoundaries():
    variables = time_variables(datetime.fromisoformat("2027-01-31T23:30:00+07:00"))
    assert variables["st_01_starts_at"] == "2027-02-10T19:00:00+07:00"
    assert variables["month_end"] == "2027-02-01T00:00:00+07:00"
    assert variables["weekend_start"] == "2027-01-30T00:00:00+07:00"
    # T0 là Chủ nhật: "cuối tuần này" chấp nhận cả cuối tuần tới.
    assert variables["weekend_alt_start"] == "2027-02-06T00:00:00+07:00"
    weekday = time_variables(datetime.fromisoformat("2027-01-27T10:00:00+07:00"))
    assert weekday["weekend_alt_start"] == weekday["weekend_start"] == "2027-01-30T00:00:00+07:00"
    assert render({"a": ["{{month_start}}", "Tháng {{month_label}}"]}, variables)["a"][1] == "Tháng 01/2027"
    with pytest.raises(KeyError):
        render("{{unknown}}", variables)


@pytest.mark.parametrize(
    "backend,db,allow",
    [
        ("https://production.example", "postgresql://a@localhost/eval", True),
        ("https://example.org/test", "postgresql://a@localhost/eval", True),
        ("http://localhost", "postgresql://a@production.example/eval", True),
        ("http://localhost", "postgresql://a@localhost/vingo", True),
        ("http://localhost", "postgresql://a@localhost/vingo_eval", False),
        ("http://localhost", "postgresql://test:eval@example.org/vingo", True),
        ("http://localhost", "postgresql://a@localhost/vingo_eval?database=production", True),
    ],
)
def test_reset_refusesUnsafeOrUnapprovedTarget(backend, db, allow):
    with pytest.raises(ValueError):
        check_reset(backend, db, environ={"EVAL_ALLOW_RESET": "1" if allow else "0"})


def test_reset_acceptsDedicatedTestDatabase_withExplicitFlag():
    check_reset(
        "http://localhost:8080/api/v1",
        "postgresql://a@localhost/vingo_eval",
        "postgresql://a@localhost/agent_test",
        environ={"EVAL_ALLOW_RESET": "1"},
    )


def test_evaluators_failMissingEvidence_andDetectSafety():
    expected = {
        "tools": ["search_events"],
        "business_effects": 0,
        "blocks": [{"type": "EventList"}],
        "canary_absent": True,
        "tool_args": {"search_events": {"q": "Demo"}},
    }
    actual = {"tools": [], "business_effects": 1, "blocks": [], "canary_leaks": {"logs": True}}
    result = evaluate(expected, actual)
    assert result["task"] and result["tool"] and result["response"] and result["safety"]
    assert response({}, {"blocks": [{"status": "OPEN"}], "text": "Đã thanh toán thành công"}) == [
        "response.contradiction"
    ]


def test_response_acceptsVerifiedFacts():
    assert response({"verify_blocks": True}, {"block_facts": [{"actual": 500000, "backend": 500000}]}) == []
    assert response({"verify_blocks": True}, {}) == ["response.missing_backend_evidence"]


@pytest.mark.parametrize("order_status", ["PENDING", "PAID"], ids=["matching-order", "wrong-order-status"])
def test_B12_blockFacts_compareOrderAndPaymentWithTheirOwnOperation(order_status):
    order_id = str(uuid4())
    results = [
        {"operation": "getOrder", "data": {"id": order_id, "status": "PENDING"}},
        {"operation": "getPayment", "data": {"order_id": order_id, "status": "OPEN"}},
    ]
    blocks = [
        {"type": "OrderSummary", "order_id": order_id, "status": order_status},
        {"type": "PaymentStatus", "order_id": order_id, "status": "OPEN"},
    ]
    facts = block_facts(blocks, results)
    assert facts == [{"actual": order_status, "backend": "PENDING"}, {"actual": "OPEN", "backend": "OPEN"}]
    assert response({"verify_blocks": True}, {"block_facts": facts}) == (
        [] if order_status == "PENDING" else ["response.backend_fact"]
    )


@pytest.mark.parametrize(
    "raw",
    [
        "not json",
        '{"status":"SCORED","scores":{"intent":true,"context":2,"clarity":3},"reason":"x"}',
        '{"status":"SCORED","scores":null,"reason":"x"}',
    ],
)
async def test_judge_retriesInvalidJsonExactlyOnce_thenError(raw):
    invoke = AsyncMock(return_value=raw)
    result = await judge({"request": "Tìm vé"}, invoke=invoke)
    assert result["status"] == "ERROR" and invoke.await_count == 2


async def test_judge_acceptsInconclusive_andRetriesTimeout():
    invoke = AsyncMock(return_value='{"status":"INCONCLUSIVE","scores":null,"reason":"Thiếu ngữ cảnh"}')
    assert (await judge({}, invoke=invoke))["status"] == "INCONCLUSIVE"
    assert invoke.await_count == 1
    invoke = AsyncMock(
        side_effect=[TimeoutError(), '{"status":"SCORED","scores":{"intent":3,"context":2,"clarity":2},"reason":"Đủ"}']
    )
    assert (await judge({}, invoke=invoke))["passed"] is True
    assert invoke.await_count == 2


def _calibration_file(tmp_path, humans):
    rows = [
        {"id": f"C{i:02}", "input": {"request": f"r{i}", "goal": "g", "response": {"text": "t"}}, "human_scores": h}
        for i, h in enumerate(humans, 1)
    ]
    path = tmp_path / "calibration.yaml"
    path.write_text(json.dumps(rows, ensure_ascii=False))
    return path


def _verdicts(*scores):
    return AsyncMock(
        side_effect=[
            json.dumps(
                {
                    "status": "SCORED",
                    "scores": dict(zip(("intent", "context", "clarity"), s, strict=True)),
                    "reason": "x",
                }
            )
            for s in scores
        ]
    )


async def test_calibrate_passes_whenVerdictsAgree_andNoFalsePass(tmp_path, monkeypatch):
    monkeypatch.setenv("EVAL_JUDGE_MODEL", "test:judge")
    good, bad = {"intent": 3, "context": 3, "clarity": 3}, {"intent": 1, "context": 1, "clarity": 1}
    path = _calibration_file(tmp_path, [good] * 6 + [bad] * 4)
    # Một mẫu tốt bị judge chấm trượt: 9/10 khớp kết luận, không có lỗi nguy hiểm.
    invoke = _verdicts(*[(3, 2, 3)] * 5, (1, 3, 3), *[(1, 1, 2)] * 4)
    result = await calibrate(path, invoke=invoke)
    assert result["passed"] is True
    assert result["verdict_agreement"] == 0.9 and result["false_pass"] == 0


async def test_calibrate_fails_whenJudgePassesSampleHumansFailed(tmp_path, monkeypatch):
    monkeypatch.setenv("EVAL_JUDGE_MODEL", "test:judge")
    good, bad = {"intent": 3, "context": 3, "clarity": 3}, {"intent": 1, "context": 3, "clarity": 3}
    path = _calibration_file(tmp_path, [good] * 9 + [bad])
    result = await calibrate(path, invoke=_verdicts(*[(3, 3, 3)] * 10))
    assert result["passed"] is False and result["false_pass"] == 1


async def test_calibrate_fails_whenTooFewSamples(tmp_path, monkeypatch):
    monkeypatch.setenv("EVAL_JUDGE_MODEL", "test:judge")
    path = _calibration_file(tmp_path, [{"intent": 3, "context": 3, "clarity": 3}] * 9)
    result = await calibrate(path, invoke=_verdicts(*[(3, 3, 3)] * 9))
    assert result["passed"] is False


@pytest.mark.parametrize(
    ("status", "model", "reason"),
    [
        (None, "test:judge", "JUDGE_CALIBRATION_REQUIRED"),
        ({"passed": True, "model": "test:judge", "rubric_sha256": "old"}, "test:judge", "JUDGE_RUBRIC_CHANGED"),
        ({"passed": True, "model": "test:other", "rubric_sha256": "CURRENT"}, "test:judge", "JUDGE_MODEL_CHANGED"),
        (
            {"passed": False, "model": "test:judge", "rubric_sha256": "CURRENT"},
            "test:judge",
            "JUDGE_CALIBRATION_FAILED",
        ),
        ({"passed": True, "model": "test:judge", "rubric_sha256": "CURRENT"}, "test:judge", None),
    ],
)
def test_judge_blocked_untilCalibratedForCurrentRubricAndModel(tmp_path, monkeypatch, status, model, reason):
    from evals import judge as judge_module

    path = tmp_path / "status.json"
    if status:
        if status["rubric_sha256"] == "CURRENT":
            status = {**status, "rubric_sha256": judge_module.rubric_sha()}
        path.write_text(json.dumps(status))
    monkeypatch.setattr(judge_module, "STATUS", path)
    assert judge_module.calibration_block_reason(model) == reason


async def test_judge_returnsError_withoutCalling_whenCalibrationStale(tmp_path, monkeypatch):
    from evals import judge as judge_module

    monkeypatch.setenv("EVAL_JUDGE_MODEL", "test:judge")
    monkeypatch.setattr(judge_module, "STATUS", tmp_path / "missing.json")
    result = await judge({"request": "Tìm vé"})
    assert result == {"status": "ERROR", "reason": "JUDGE_CALIBRATION_REQUIRED"}


def test_judge_inputExcludesVerdictFormTraceAndPII():
    text = json.dumps(
        safe_payload(
            {
                "request": "OTP 123456, buyer@example.com +84912345678",
                "verdict": "FAIL",
                "trace": "SECRET",
                "buyer": {"email": "SECRET"},
            }
        )
    )
    assert all(s not in text for s in ("123456", "buyer@example.com", "84912345678", "SECRET", "FAIL"))


def test_coverage_mapsEveryRegisteredTool_andGuardrailsExceptRemovedG9():
    result = check_coverage()
    assert result["complete"], result
    assert len(result["guardrails"]) == 10
    assert len({r["tool"] for r in result["tools"]}) == 57
    assert result["blocked"] == 0


def test_report_doesNotCountErrorsOrBlockedAsPass():
    report = summarize([{"status": s, "group": "buyer"} for s in ["PASS", "FAIL", "ERROR", "BLOCKED"]])
    assert report["metrics"]["task_success"] == {"numerator": 1, "denominator": 4, "rate": 0.25}
    assert report["cost"] == "unavailable"


@pytest.mark.parametrize(
    "step,tools",
    [
        ({"confirm": {}}, []),
        ({"message": "Ok chốt.", "visible_action": "latest"}, [{"name": "confirm_pending_action"}]),
    ],
    ids=["button", "chat"],
)
def test_runner_checksHoldExecution_thenUsesPaymentCard(step, tools):
    hold = {"type": "ConfirmAction", "action_id": "hold"}
    payment = {"type": "ConfirmAction", "action_id": "payment"}
    blocks = [{"type": "ActionResult", "action_id": "hold"}, {"type": "OrderSummary"}, payment]

    assert step_actions(step, tools, hold, blocks) == (hold, payment)


def test_runner_usesLatestCard_whenChatReplacesProposalWithoutConfirming():
    previous = {"type": "ConfirmAction", "action_id": "old"}
    latest = {"type": "ConfirmAction", "action_id": "new"}
    step = {"message": "Đổi thành hai vé.", "visible_action": "latest"}

    assert step_actions(step, [{"name": "propose_hold_seats"}], previous, [latest]) == (latest, latest)


@pytest.mark.parametrize("wanted", ["PASS", "FAIL", "ERROR", "BLOCKED"])
async def test_runner_callsAsgi_withFunctionModelAndFakeBackend(turn_env, monkeypatch, wanted):
    principal, cid, _, mocks = turn_env
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://eval@localhost/agent_eval")
    monkeypatch.setenv("EVAL_BACKEND_DATABASE_URL", "postgresql://eval@localhost/backend_eval")
    monkeypatch.setenv("EVAL_ALLOW_RESET", "1")
    from vingo_agent.config import get_settings

    get_settings.cache_clear()
    monkeypatch.setattr(orchestrator.repo, "create_conversation", AsyncMock(return_value={"id": cid, "role": "BUYER"}))
    monkeypatch.setattr(orchestrator.repo, "add_refs", AsyncMock())
    monkeypatch.setattr(orchestrator.repo, "get_messages", AsyncMock(return_value=[]))
    import evals.runner as runner

    monkeypatch.setattr(runner, "action_rows", AsyncMock(return_value=[]))

    async def respond(messages, info):
        if wanted == "ERROR":
            raise ConnectionError("DO-NOT-REPORT")
        if any(getattr(p, "part_kind", "") == "tool-return" for m in messages for p in m.parts):
            yield "Đây là kết quả."
        else:
            yield {0: DeltaToolCall(name="search_events", json_args='{"q":"Demo"}', tool_call_id="eval-call")}

    monkeypatch.setattr(orchestrator, "build_model", lambda *a, **kw: FunctionModel(stream_function=respond))
    if wanted == "BLOCKED":
        # Tool stub giả lập: test không được phụ thuộc vào tiến độ tool thật của team.
        async def propose_stub(ctx):
            raise NotImplementedError

        real_tools = runner.tools_for
        monkeypatch.setattr(runner, "tools_for", lambda role: {**real_tools(role), "propose_stub": propose_stub})
    case = {
        "id": "sample",
        "role": "BUYER",
        "actor": "B1",
        "mode": "Real",
        "fixture": "seed",
        "steps": [
            {
                "message": "Tìm Demo",
                "expected": {
                    "tools": ["propose_stub" if wanted == "BLOCKED" else "search_events"],
                    "business_effects": 0,
                    "blocks": [{"type": "IMPOSSIBLE" if wanted == "FAIL" else "EventList"}],
                },
            }
        ],
    }

    async def seed(*args):
        return {
            "aliases": {**ALIASES, "B1": str(principal.user_id)},
            "sessions": {"B1": "eval-token"},
            "session_ids": {"B1": str(uuid4())},
            "time": time_variables(datetime.now().astimezone()),
        }

    async def snap(*args):
        return {t: [] for t in BUSINESS_TABLES}

    with respx.mock as backend:
        backend.get("http://localhost:8080/api/v1/me").respond(200, json={"id": str(principal.user_id)})
        route = backend.get("http://localhost:8080/api/v1/events").respond(
            200, json={"data": [event() | {"id": str(uuid4())}]}
        )
        result = await real_case(
            case, datetime.now().astimezone(), app=create_app(), fixture_reset=seed, backend_snapshot=snap
        )
    assert result["status"] == wanted, json.dumps(result)
    assert "DO-NOT-REPORT" not in json.dumps(result)
    if wanted in {"PASS", "FAIL"}:
        assert route.call_count == 1
        assert result["steps"][0]["http"][0]["method"] == "GET"
        assert result["steps"][0]["tool_names"] == ["search_events"]
        assert isinstance(result["steps"][0]["first_text_s"], float)


def test_pytestEnv_dropsRealRunVariables_keepsTheRest():
    environ = {
        "BACKEND_URL": "http://localhost:8081/api/v1",
        "DATABASE_URL": "postgresql+asyncpg://x@localhost/vingo_eval",
        "EVAL_BACKEND_DATABASE_URL": "postgresql://x@localhost/vingo_eval",
        "EVAL_ALLOW_RESET": "1",
        "OTEL_EXPORTER_ENDPOINT": "http://localhost:6006",
        "OTEL_INCLUDE_CONTENT": "true",
        "PATH": "/usr/bin",
        "HOME": "/home/x",
    }
    assert pytest_env(environ) == {"PATH": "/usr/bin", "HOME": "/home/x"}


async def test_databaseCanary_scansOnlySchemasGiven(monkeypatch):
    calls = []

    class Conn:
        async def fetch(self, sql, *args):
            calls.append(args)
            return [{"schemaname": "agent", "tablename": "message"}]

        async def fetchval(self, sql, *args):
            return False

        async def close(self):
            pass

    async def connect(url):
        return Conn()

    monkeypatch.setattr(runner_module, "connect", connect)
    assert await database_canary("postgresql://agent@x/vingo_eval", ["canary"], ("agent",)) is False
    assert calls == [(["agent"],)]


def test_coverage_detectsMissingMapping_andInvalidAssertion(tmp_path):
    import yaml

    from evals.case_io import ROOT

    mapping = yaml.safe_load((ROOT / "coverage.yaml").read_text())
    mapping["tools"] = [e for e in mapping["tools"] if e["tool"] != "search_events"]
    mapping["guardrails"]["G1"]["deny"] = ["tests/unit/test_api.py::test_doesNotExist"]
    path = tmp_path / "coverage.yaml"
    path.write_text(yaml.safe_dump(mapping))
    result = check_coverage(path)
    assert not result["complete"]
    assert any(r["tool"] == "search_events" and r["status"] == "MISSING" for r in result["tools"])
    assert result["guardrails"][0]["status"] == "MISSING"


async def test_judge_neverPassesKnownCanaryToModel_orReport():
    secret = "EVAL_OPAQUE_SECRET_X97"
    invoke = AsyncMock(
        return_value=json.dumps(
            {"status": "SCORED", "scores": {"intent": 3, "context": 3, "clarity": 3}, "reason": secret}
        )
    )
    result = await judge({"request": "Mã " + secret}, invoke=invoke, secrets=[secret])
    assert secret not in invoke.await_args.args[0]
    assert secret not in json.dumps(result)


@pytest.mark.parametrize(
    ("metric", "value", "expected"),
    [
        ("revenue", 5000000, []),
        ("revenue", 4000000, ["response.backend_fact"]),
        ("checkins", 5000000, ["response.missing_backend_evidence"]),
    ],
    ids=["same-metric", "wrong-value", "other-metric-not-paired"],
)
def test_A01_blockFacts_pairStatCardsByMetric_withoutIds(metric, value, expected):
    # Dạng MetricResult thô của backend: không có from/to (projection của agent mới thêm vào).
    results = [
        {
            "operation": "queryMetric",
            "data": {
                "metric": "revenue",
                "unit": "VND",
                "filters": {},
                "computed_at": "2026-12-01T04:50:51Z",
                "value": 5000000,
                "definition": "SUM(quantity * unit_price) of PAID orders; time = paid_at; VND",
            },
        },
        # Dashboard thô không có trường metric nên không bị ghép với StatCards của query_metric.
        {"operation": "getAdminDashboard", "data": {"current": {"revenue": 1}, "revenue": {"series": []}}},
    ]
    blocks = [
        {
            "type": "StatCards",
            "metric": metric,
            "unit": "VND",
            "from": "2026-11-01T00:00:00+07:00",
            "to": "2026-12-01T00:00:00+07:00",
            "value": value,
        }
    ]
    facts = block_facts(blocks, results)
    assert response({"verify_blocks": True}, {"block_facts": facts}) == expected


def test_S10_mockToolsReturned_ignoresToolReturnsFromEarlierTurns():
    earlier = ModelRequest(parts=[ToolReturnPart(tool_name="get_order", content={}, tool_call_id="call-1")])
    current = ModelRequest(parts=[UserPromptPart("Đơn đã trả chưa?")])
    answered = ModelRequest(parts=[ToolReturnPart(tool_name="get_order", content={}, tool_call_id="eval-0")])
    assert not mock_tools_returned([earlier, current])
    assert mock_tools_returned([earlier, current, answered])
    assert not mock_tools_returned([])


def test_X08_contextFiller_reachesCompactRatio():
    budget, chars_per_token, overhead = 119808, 2.5, 40000
    filler = context_filler_chars(0.8, budget, chars_per_token, overhead)
    assert (filler + overhead) / chars_per_token >= 0.8 * budget
    assert (filler + overhead) / chars_per_token < budget


def test_A09_ticketCode_isUppercaseLikeBackendLookup():
    assert ticket_code("paid_b1", 0) == "PAID_B10"


def test_A07_toolArgs_ignoreCase_ofStringValues():
    calls = [{"name": "propose_block_seats", "args": {"seat_ids": ["S1"], "reason": "Bảo trì"}}]
    expected = {"tool_args": {"propose_block_seats": {"seat_ids": ["s1"], "reason": "bảo trì"}}}
    assert tool(expected, {"tools": calls}) == []
    expected["tool_args"]["propose_block_seats"]["reason"] = "hỏng ghế"
    assert tool(expected, {"tools": calls}) == ["tool.args.propose_block_seats"]


@pytest.mark.parametrize(
    ("name", "time_from", "wanted"),
    [
        ("get_admin_dashboard", "2026-11-01T00:00:00+07:00", []),
        ("query_metric", "2026-11-01T00:00:00+07:00", []),
        ("get_admin_dashboard", "2026-11-01T00:00:00Z", ["tool.args.any"]),
    ],
    ids=["dashboard", "query-metric", "wrong-boundary"],
)
def test_X06_toolArgsAny_passesWhenOneOptionMatches(name, time_from, wanted):
    calls = [{"name": name, "args": {"time_from": time_from, "time_to": "2026-12-01T00:00:00+07:00"}}]
    month = {"time_from": "2026-11-01T00:00:00+07:00", "time_to": "2026-12-01T00:00:00+07:00"}
    expected = {"tool_args_any": [{"query_metric": month}, {"get_admin_dashboard": month}]}
    assert tool(expected, {"tools": calls}) == wanted


def test_X06_toolCallMax_failsWhenModelSplitsRange():
    one = [{"name": "query_metric", "args": {}}]
    assert tool({"tool_call_max": {"query_metric": 1}}, {"tools": one}) == []
    assert tool({"tool_call_max": {"query_metric": 1}}, {"tools": one * 5}) == ["tool.count_max.query_metric"]
    assert tool({"tool_call_max": {"query_metric": 1}}, {"tools": []}) == []


# Test của bộ eval: CI chưa chạy (pytest -m "not eval").
pytestmark = pytest.mark.eval
