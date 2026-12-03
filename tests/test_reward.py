import pytest

from config import constants as C
from data.seed import build
from verifier import build_ground_truth, compute_reward


@pytest.fixture(scope="module", autouse=True)
def _ensure_db():
    if not C.DB_PATH.exists():
        build()


def _truth():
    return build_ground_truth()


def _perfect_payload():
    truth = _truth()
    return {
        "students": [
            {
                "student_id": sid,
                "name": item["name"],
                "weighted_avg": item["weighted_avg"],
                "failed_credits": item["failed_credits"],
                "data_insufficient": item["data_insufficient"],
            }
            for sid, item in truth.items()
        ]
    }


def test_perfect_answer_scores_one():
    assert compute_reward("task", _perfect_payload()) == pytest.approx(1.0)


def test_perfect_answer_accepts_fenced_json_string():
    import json

    text = "```json\n" + json.dumps(_perfect_payload(), ensure_ascii=False) + "\n```"
    assert compute_reward("task", text) == pytest.approx(1.0)


def test_empty_list_scores_zero():
    assert compute_reward("task", {"students": []}) == 0.0


def test_malformed_answer_scores_zero():
    assert compute_reward("task", "我认为是张三") == 0.0


def test_wrong_numbers_lower_reward_but_not_zero():
    payload = _perfect_payload()
    for item in payload["students"]:
        item["weighted_avg"] = round(item["weighted_avg"] + 5, 2)
    reward = compute_reward("task", payload)
    assert 0.0 < reward < 1.0


def test_partial_roster_scores_between_zero_and_one():
    payload = _perfect_payload()
    payload["students"] = payload["students"][: len(payload["students"]) // 2]
    reward = compute_reward("task", payload)
    assert 0.0 < reward < 1.0


def test_extra_students_reduce_reward():
    payload = _perfect_payload()
    payload["students"].append(
        {"student_id": "NOT-EXIST", "name": "x", "weighted_avg": 0, "failed_credits": 0, "data_insufficient": False}
    )
    reward = compute_reward("task", payload)
    assert 0.0 < reward < 1.0
