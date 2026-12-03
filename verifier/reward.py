"""RLVR 奖励计算：名单重叠度（连续 F1）× 字段正确率。

核心入口 compute_reward(requirement, answer) -> float，返回值落在 [0, 1]。
不校验智能体的调用轨迹，也不调用任何大模型接口。
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from config import constants as C
from verifier.ground_truth import build_ground_truth, resolve_scope


class AnswerFormatError(ValueError):
    """提交内容无法解析为预期的 JSON 结构。"""


def _strip_code_fence(text: str) -> str:
    text = text.strip()
    text = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _parse_answer(answer: Any) -> dict[str, Any]:
    if isinstance(answer, dict):
        return answer
    if not isinstance(answer, str):
        raise AnswerFormatError(f"不支持的提交类型：{type(answer).__name__}")

    text = _strip_code_fence(answer)
    start = text.find("{")
    if start == -1:
        raise AnswerFormatError("提交内容中未找到 JSON 对象")

    depth = 0
    end = -1
    for index in range(start, len(text)):
        char = text[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                end = index
                break
    if end == -1:
        raise AnswerFormatError("JSON 对象不完整")

    try:
        payload = json.loads(text[start : end + 1])
    except json.JSONDecodeError as exc:
        raise AnswerFormatError(f"JSON 解析失败：{exc.msg}") from exc
    if not isinstance(payload, dict):
        raise AnswerFormatError("JSON 顶层必须是对象")
    return payload


def _extract_students(payload: dict[str, Any]) -> list[dict[str, Any]]:
    for key in ("students", "data", "result"):
        if isinstance(payload.get(key), dict):
            inner = payload[key]
            if isinstance(inner.get("students"), list):
                return inner["students"]
        if isinstance(payload.get(key), list):
            return payload[key]
    if isinstance(payload.get("students"), list):
        return payload["students"]
    raise AnswerFormatError("未找到 students 列表")


def _as_float(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return None
    return None


def _as_bool(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in ("true", "1", "yes", "是"):
            return True
        if lowered in ("false", "0", "no", "否"):
            return False
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return bool(value)
    return False


def _field_accuracy(item: dict[str, Any], truth: dict[str, Any]) -> float:
    checks: list[float] = []

    avg = _as_float(item.get("weighted_avg"))
    if avg is None:
        checks.append(0.0)
    else:
        checks.append(1.0 if abs(avg - truth["weighted_avg"]) <= C.AVG_SCORE_TOLERANCE else 0.0)

    failed = _as_float(item.get("failed_credits"))
    if failed is None:
        checks.append(0.0)
    else:
        checks.append(1.0 if abs(failed - truth["failed_credits"]) <= C.CREDITS_TOLERANCE else 0.0)

    insufficient = _as_bool(item.get("data_insufficient"))
    checks.append(1.0 if insufficient == truth["data_insufficient"] else 0.0)

    return sum(checks) / len(checks)


def _f1(predicted: set[str], truth: set[str]) -> float:
    if not predicted and not truth:
        return 1.0
    if not predicted or not truth:
        return 0.0
    hit = len(predicted & truth)
    if hit == 0:
        return 0.0
    precision = hit / len(predicted)
    recall = hit / len(truth)
    return 2 * precision * recall / (precision + recall)


def explain(
    requirement: str,
    answer: Any,
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    """返回奖励与明细，供样例展示使用。"""
    college, semester = resolve_scope(requirement, db_path)
    scope = {"college": college, "semester": semester}
    truth = build_ground_truth(db_path, college=college, semester=semester)
    truth_ids = set(truth)

    try:
        payload = _parse_answer(answer)
        items = _extract_students(payload)
    except AnswerFormatError as exc:
        return {
            "reward": 0.0,
            "reason": f"format_error: {exc}",
            "scope": scope,
            "predicted_count": 0,
            "truth_count": len(truth_ids),
            "f1": 0.0,
            "field_accuracy": 0.0,
            "matched": 0,
            "missing": sorted(truth_ids),
            "extra": [],
        }

    predicted: dict[str, dict[str, Any]] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        student_id = item.get("student_id")
        if isinstance(student_id, str) and student_id.strip():
            predicted[student_id.strip()] = item

    predicted_ids = set(predicted)
    matched_ids = predicted_ids & truth_ids

    f1 = _f1(predicted_ids, truth_ids)
    if matched_ids:
        field_accuracy = sum(_field_accuracy(predicted[sid], truth[sid]) for sid in matched_ids) / len(matched_ids)
    else:
        field_accuracy = 0.0

    denominator = C.REWARD_F1_WEIGHT * C.REWARD_FIELD_WEIGHT
    if denominator <= 0:
        reward = 0.0
    else:
        reward = (C.REWARD_F1_WEIGHT * f1) * (C.REWARD_FIELD_WEIGHT * field_accuracy) / denominator

    reward = max(0.0, min(1.0, reward))
    return {
        "reward": round(reward, 4),
        "reason": "ok",
        "scope": scope,
        "predicted_count": len(predicted_ids),
        "truth_count": len(truth_ids),
        "f1": round(f1, 4),
        "field_accuracy": round(field_accuracy, 4),
        "matched": len(matched_ids),
        "missing": sorted(truth_ids - predicted_ids),
        "extra": sorted(predicted_ids - truth_ids),
    }


def compute_reward(
    requirement: str,
    answer: Any,
    db_path: Path | str | None = None,
) -> float:
    """训练 Harness 直接调用的统一入口，返回 0~1 的客观奖励。"""
    try:
        return float(explain(requirement, answer, db_path)["reward"])
    except Exception:  # noqa: BLE001 - 验证器绝不向训练循环抛异常
        return 0.0
