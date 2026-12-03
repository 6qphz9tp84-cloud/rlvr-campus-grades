"""从业务数据库独立重算标准答案（不与 env API 共享实现，避免验证器被环境逻辑污染）。"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from config import constants as C


def resolve_scope(
    requirement: str | None = None,
    db_path: Path | str | None = None,
) -> tuple[str, str]:
    """从自然语言需求中解析统计范围，未命中时回退到配置默认值。"""
    college = C.TARGET_COLLEGE
    semester = C.TARGET_SEMESTER
    if not requirement or not isinstance(requirement, str):
        return college, semester

    db_path = Path(db_path or C.DB_PATH)
    conn = sqlite3.connect(db_path)
    try:
        names = [row[0] for row in conn.execute("SELECT college_name FROM colleges ORDER BY college_id")]
    finally:
        conn.close()

    for name in names:
        if name in requirement:
            college = name
            break
    for candidate in C.ALL_SEMESTERS:
        if candidate in requirement:
            semester = candidate
            break
    return college, semester


def build_ground_truth(
    db_path: Path | str | None = None,
    college: str | None = None,
    semester: str | None = None,
) -> dict[str, dict]:
    """返回需要学业预警的学生：{student_id: {...}}。"""
    db_path = Path(db_path or C.DB_PATH)
    college = college or C.TARGET_COLLEGE
    semester = semester or C.TARGET_SEMESTER

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        college_row = conn.execute(
            "SELECT college_id FROM colleges WHERE college_name = ?", (college,)
        ).fetchone()
        if college_row is None:
            raise ValueError(f"未知学院：{college}")

        rows = conn.execute(
            """
            SELECT s.student_id,
                   s.name,
                   s.major,
                   e.course_id,
                   e.score,
                   e.status,
                   cr.credits
            FROM students s
            JOIN classes cl ON cl.class_id = s.class_id
            LEFT JOIN enrollments e
                   ON e.student_id = s.student_id AND e.semester = ?
            LEFT JOIN courses cr ON cr.course_id = e.course_id
            WHERE cl.college_id = ?
            ORDER BY s.student_id
            """,
            (semester, college_row["college_id"]),
        ).fetchall()

        major_courses: dict[str, set[str]] = {}
        for row in conn.execute("SELECT course_id, major FROM course_majors"):
            major_courses.setdefault(row["major"], set()).add(row["course_id"])
    finally:
        conn.close()

    per_student: dict[str, dict] = {}
    for row in rows:
        entry = per_student.setdefault(
            row["student_id"],
            {"name": row["name"], "major": row["major"], "courses": {}},
        )
        if row["course_id"] is None:
            continue
        if row["course_id"] not in major_courses.get(row["major"], set()):
            continue
        if row["status"] in C.EXCLUDED_STATUSES:
            continue
        if row["score"] is None:
            if row["status"] not in C.ZERO_SCORE_STATUSES:
                continue
            score = 0.0
        else:
            score = float(row["score"])
        if row["status"] in C.ZERO_SCORE_STATUSES:
            score = 0.0
        current = entry["courses"].get(row["course_id"])
        if current is None or score > current[0]:
            entry["courses"][row["course_id"]] = (score, float(row["credits"] or 0.0))

    warned: dict[str, dict] = {}
    for student_id, entry in per_student.items():
        courses = entry["courses"]
        valid_count = len(courses)
        total_credits = sum(credits for _, credits in courses.values())
        if total_credits > 0:
            weighted_avg = sum(score * credits for score, credits in courses.values()) / total_credits
        else:
            weighted_avg = 0.0
        failed_credits = sum(
            credits for score, credits in courses.values() if score < C.PASS_LINE
        )

        if weighted_avg < C.WARNING_AVG_THRESHOLD or failed_credits >= C.WARNING_FAILED_CREDITS_THRESHOLD:
            warned[student_id] = {
                "name": entry["name"],
                "weighted_avg": round(weighted_avg, 2),
                "failed_credits": round(failed_credits, 2),
                "data_insufficient": valid_count < C.MIN_VALID_COURSES,
                "valid_courses": valid_count,
            }
    return warned
