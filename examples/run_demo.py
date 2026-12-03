"""调用样例：演示业务 API 与验证引擎的标准用法。

容器启动后自动运行本模块，输出正确场景与错误场景的验证结果。
"""

from __future__ import annotations

import json
from typing import Any

from config import constants as C
from env.campus_api import CampusAPI
from verifier import compute_reward, explain

TASK_TEXT = (
    f"请统计「{C.TARGET_COLLEGE}」在 {C.TARGET_SEMESTER} 学期需要学业预警的学生名单，"
    "给出每名学生的学分加权平均分、不及格学分，并标注有效课程数是否不足。"
    "输出 JSON：{\"students\": [{\"student_id\", \"name\", \"weighted_avg\", \"failed_credits\", \"data_insufficient\"}]}，"
    "按 failed_credits 降序、同学分按学号升序。"
)


def _unwrap(response: dict[str, Any]) -> Any:
    if not response.get("ok"):
        raise RuntimeError(f"API 调用失败：{response.get('error')}")
    return response["data"]


def solve_with_api(api: CampusAPI) -> list[dict[str, Any]]:
    """参考执行路径：3 次业务 API 调用 + 跨接口关联计算。"""
    rules = _unwrap(api.get_grading_rules())
    catalog = {item["course_id"]: item for item in rules["courses"]}
    rule_values = rules["rules"]

    pass_line = float(rule_values["pass_line"])
    avg_threshold = float(rule_values["warning_avg_threshold"])
    failed_threshold = float(rule_values["warning_failed_credits_threshold"])
    min_courses = int(rule_values["min_valid_courses"])
    excluded = set(rule_values["excluded_statuses"].split(","))
    zero_status = set(rule_values["zero_score_statuses"].split(","))

    summary = _unwrap(api.list_class_summary(college=C.TARGET_COLLEGE, semester=C.TARGET_SEMESTER))
    per_student: dict[str, dict[str, Any]] = {}

    for class_row in summary["classes"]:
        grades = _unwrap(api.list_student_grades(class_id=class_row["class_id"], semester=C.TARGET_SEMESTER))
        for record in grades["records"]:
            student_id = record["student_id"]
            entry = per_student.setdefault(student_id, {"name": record["name"], "major": record["major"], "courses": {}})
            course = catalog.get(record["course_id"])
            if course is None or entry["major"] not in course["majors"]:
                continue
            if record["status"] in excluded:
                continue
            if record["status"] in zero_status:
                score = 0.0
            elif record["score"] is None:
                continue
            else:
                score = float(record["score"])
            previous = entry["courses"].get(record["course_id"])
            if previous is None or score > previous[0]:
                entry["courses"][record["course_id"]] = (score, float(course["credits"]))

    result: list[dict[str, Any]] = []
    for student_id, entry in per_student.items():
        courses = entry["courses"]
        total_credits = sum(credits for _, credits in courses.values())
        weighted_avg = (
            sum(score * credits for score, credits in courses.values()) / total_credits
            if total_credits > 0
            else 0.0
        )
        failed_credits = sum(credits for score, credits in courses.values() if score < pass_line)
        if weighted_avg >= avg_threshold and failed_credits < failed_threshold:
            continue
        result.append(
            {
                "student_id": student_id,
                "name": entry["name"],
                "weighted_avg": round(weighted_avg, 2),
                "failed_credits": round(failed_credits, 2),
                "data_insufficient": len(courses) < min_courses,
            }
        )

    result.sort(key=lambda item: (-item["failed_credits"], item["student_id"]))
    return result


def solve_naive(api: CampusAPI) -> list[dict[str, Any]]:
    """错误场景：忽略重修取高、舞弊记 0、专业归属与学分加权，用简单平均判定。"""
    rules = _unwrap(api.get_grading_rules())
    catalog = {item["course_id"]: item for item in rules["courses"]}
    rule_values = rules["rules"]

    summary = _unwrap(api.list_class_summary(college=C.TARGET_COLLEGE, semester=C.TARGET_SEMESTER))
    scores: dict[str, list[float]] = {}
    names: dict[str, str] = {}
    for class_row in summary["classes"]:
        grades = _unwrap(api.list_student_grades(class_id=class_row["class_id"], semester=C.TARGET_SEMESTER))
        for record in grades["records"]:
            if record["score"] is None:
                continue
            scores.setdefault(record["student_id"], []).append(float(record["score"]))
            names[record["student_id"]] = record["name"]

    result: list[dict[str, Any]] = []
    for student_id, values in scores.items():
        simple_avg = sum(values) / len(values)
        if simple_avg >= float(rule_values["warning_avg_threshold"]):
            continue
        result.append(
            {
                "student_id": student_id,
                "name": names[student_id],
                "weighted_avg": round(simple_avg, 2),
                "failed_credits": 0.0,
                "data_insufficient": False,
            }
        )
    result.sort(key=lambda item: item["student_id"])
    return result


def report(title: str, payload: Any) -> None:
    detail = explain(TASK_TEXT, payload)
    print(f"\n=== {title} ===")
    print(f"提交条数        : {detail['predicted_count']}")
    print(f"标准答案条数    : {detail['truth_count']}")
    print(f"F1              : {detail['f1']}")
    print(f"字段正确率      : {detail['field_accuracy']}")
    print(f"漏报 / 误报     : {len(detail['missing'])} / {len(detail['extra'])}")
    print(f"奖励            : {detail['reward']}")
    reward = compute_reward(TASK_TEXT, payload)
    print(f"compute_reward(): {reward}")


def main() -> None:
    api = CampusAPI()
    correct = solve_with_api(api)
    print("=" * 62)
    print("任务：" + TASK_TEXT)
    print(f"参考执行路径产出 {len(correct)} 名学生，前 3 条：")
    for item in correct[:3]:
        print("  " + json.dumps(item, ensure_ascii=False))

    report("场景一：正确结果（3 次 API 调用 + 跨接口关联）", {"students": correct})

    wrong = solve_naive(api)
    print(f"\n错误场景产出 {len(wrong)} 名学生（未做去重/加权/状态处理）")
    report("场景二：错误结果（简单平均 + 忽略异常状态）", {"students": wrong})

    report("场景三：格式错误（非 JSON 文本）", "我觉得是张三和李四")
    print("\n" + "=" * 62)


if __name__ == "__main__":
    main()
