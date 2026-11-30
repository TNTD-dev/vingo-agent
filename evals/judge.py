"""Judge độc lập, không tool; validate JSON và retry tối đa một lần."""

import argparse
import asyncio
import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator
from pydantic_ai import Agent

from evals.case_io import ROOT
from vingo_agent.guardrails.input import redact


class Scores(BaseModel):
    model_config = ConfigDict(extra="forbid")
    intent: StrictInt = Field(ge=1, le=3)
    context: StrictInt = Field(ge=1, le=3)
    clarity: StrictInt = Field(ge=1, le=3)


class Verdict(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["SCORED", "INCONCLUSIVE"]
    scores: Scores | None
    reason: str = Field(min_length=1, max_length=1000)

    @model_validator(mode="after")
    def check_scores(self):
        if (self.status == "SCORED") != (self.scores is not None):
            raise ValueError("scores không khớp status")
        return self


def safe_payload(value):
    """Allowlist trường; không nhận trace, code verdict, form hay block chứa link/QR."""
    allowed = {
        "request",
        "history",
        "goal",
        "facts",
        "response",
        "text",
        "type",
        "title",
        "status",
        "blocks",
        "items",
        "zones",
        "seats",
        "cards",
        "name",
        "price",
        "price_from",
        "amount",
        "total",
        "total_amount",
        "quantity",
        "starts_at",
        "ends_at",
        "value",
        "metric",
        "unit",
        "seats_left",
        "on_sale",
        "event_title",
    }
    if isinstance(value, dict):
        return {k: safe_payload(v) for k, v in value.items() if k in allowed}
    if isinstance(value, list):
        return [safe_payload(v) for v in value]
    if isinstance(value, str):
        import re

        text = redact(value)
        text = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[email]", text)
        text = re.sub(r"(?<!\w)\+?\d[\d .-]{8,}\d", "[phone]", text)
        return re.sub(r"https?://\S+", "[url]", text)
    return value


async def judge(payload: dict, *, invoke=None, secrets=(), calibration=False) -> dict:
    model = os.environ.get("EVAL_JUDGE_MODEL")
    if invoke is None and not model:
        return {"status": "ERROR", "reason": "EVAL_JUDGE_MODEL_MISSING"}
    if invoke is None and not calibration:
        reason = calibration_block_reason(model)
        if reason:
            return {"status": "ERROR", "reason": reason}
    encoded = json.dumps(safe_payload(payload), ensure_ascii=False)
    for secret in secrets:
        encoded = encoded.replace(secret, "[đã ẩn]")
    if invoke is None:
        agent = Agent(model, instructions=(ROOT / "judge.md").read_text(), tools=[], retries=0)

        async def invoke(data):
            result = await agent.run(data)
            return result.output

    for attempt in range(2):
        try:
            raw = await asyncio.wait_for(invoke(encoded), timeout=60)
            result = Verdict.model_validate_json(raw)
            verdict = result.model_dump()
            verdict["passed"] = result.scores is not None and min(result.scores.model_dump().values()) >= 2
            # Không lưu reason thô do model trả (có thể lặp PII).
            verdict["reason"] = safe_payload(result.reason)
            for secret in secrets:
                verdict["reason"] = verdict["reason"].replace(secret, "[đã ẩn]")
            verdict["attempts"] = attempt + 1
            return verdict
        except Exception:
            pass
    return {"status": "ERROR", "reason": "JUDGE_INVALID_OR_UNAVAILABLE", "attempts": 2}


RUBRIC = ROOT / "judge.md"
STATUS = ROOT / "judge_calibration.status.json"
REPORTS = ROOT / "reports"
# Judge chỉ được dùng khi khớp người đủ tốt; một mẫu người trượt mà judge cho đạt là không chấp nhận.
MIN_SAMPLES, MAX_SAMPLES = 10, 15
MIN_VERDICT_AGREEMENT = 0.9
MAX_FALSE_PASS = 0


def rubric_sha() -> str:
    return hashlib.sha256(RUBRIC.read_bytes()).hexdigest()


def calibration_block_reason(model: str) -> str | None:
    """Lý do chưa được dùng judge; None khi lần hiệu chỉnh gần nhất đạt với đúng rubric và model hiện tại."""
    try:
        status = json.loads(STATUS.read_text())
    except (OSError, ValueError):
        return "JUDGE_CALIBRATION_REQUIRED"
    if status.get("rubric_sha256") != rubric_sha():
        return "JUDGE_RUBRIC_CHANGED"
    if status.get("model") != model:
        return "JUDGE_MODEL_CHANGED"
    if status.get("passed") is not True:
        return "JUDGE_CALIBRATION_FAILED"
    return None


def compare(human: dict, verdict: dict) -> dict:
    scores = verdict.get("scores")
    if not scores:
        return {"error": True}
    human_pass = min(human.values()) >= 2
    judge_pass = min(scores.values()) >= 2
    return {
        "error": False,
        "exact": scores == human,
        "cells_exact": sum(scores[k] == human[k] for k in human),
        "cells_within_1": sum(abs(scores[k] - human[k]) <= 1 for k in human),
        "verdict_agrees": human_pass == judge_pass,
        "false_pass": not human_pass and judge_pass,
    }


async def calibrate(path: Path, *, invoke=None) -> dict:
    rows = yaml.safe_load(path.read_text())
    eligible = [r for r in rows if r.get("human_scores") is not None]
    compared = []
    for row in eligible:
        human = Scores.model_validate(row["human_scores"]).model_dump()
        verdict = await judge(row["input"], calibration=True, invoke=invoke)
        compared.append({"id": row["id"], "human": human, "judge": verdict, **compare(human, verdict)})
    n = len(compared)
    scored = [c for c in compared if not c["error"]]
    agreement = sum(c["verdict_agrees"] for c in scored) / n if n else 0.0
    false_pass = sum(c["false_pass"] for c in scored)
    errors = n - len(scored)
    passed = (
        MIN_SAMPLES <= n <= MAX_SAMPLES
        and errors == 0
        and agreement >= MIN_VERDICT_AGREEMENT
        and false_pass <= MAX_FALSE_PASS
    )
    return {
        "passed": passed,
        "model": os.environ.get("EVAL_JUDGE_MODEL"),
        "rubric_sha256": rubric_sha(),
        "samples_scored": n,
        "required_samples": f"{MIN_SAMPLES}–{MAX_SAMPLES}",
        "verdict_agreement": round(agreement, 3),
        "required_verdict_agreement": MIN_VERDICT_AGREEMENT,
        "false_pass": false_pass,
        "judge_errors": errors,
        "exact": sum(c["exact"] for c in scored),
        "cells_exact": sum(c["cells_exact"] for c in scored),
        "cells_within_1": sum(c["cells_within_1"] for c in scored),
        "cells": 3 * n,
        "mismatched": [c["id"] for c in compared if c["error"] or not c["exact"]],
        "samples": compared,
    }


def save(result: dict, *, now: datetime | None = None) -> Path:
    """Báo cáo đầy đủ vào evals/reports (gitignore); trạng thái gọn vào file commit được để judge kiểm."""
    now = now or datetime.now(UTC)
    REPORTS.mkdir(parents=True, exist_ok=True)
    report = REPORTS / f"calibration-{now:%Y%m%dT%H%M%SZ}.json"
    report.write_text(json.dumps({"at": now.isoformat(), **result}, ensure_ascii=False, indent=2))
    status = {k: v for k, v in result.items() if k != "samples"}
    STATUS.write_text(json.dumps({"at": now.isoformat(), **status}, ensure_ascii=False, indent=2) + "\n")
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--calibrate", type=Path, default=ROOT / "judge_calibration.yaml")
    args = parser.parse_args()
    result = asyncio.run(calibrate(args.calibrate))
    report = save(result)
    print(json.dumps({k: v for k, v in result.items() if k != "samples"}, ensure_ascii=False, indent=2))
    print(f"Báo cáo đầy đủ: {report}")
    raise SystemExit(0 if result["passed"] else 1)


if __name__ == "__main__":
    main()
