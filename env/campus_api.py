"""教务业务查询 API。

智能体只能通过这些方法获取数据，无法直接访问数据库。
所有方法统一返回 dict：{"ok": True, "data": ...} 或 {"ok": False, "error": {...}}，
任何异常都会被捕获并转换为结构化错误，不会中断调用方流程。
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from config import constants as C


class CampusAPIError(Exception):
    """业务 API 的可预期错误。"""


class CampusAPI:
    def __init__(self, db_path: Path | str | None = None) -> None:
        self._db_path = Path(db_path or C.DB_PATH)
        if not self._db_path.exists():
            raise CampusAPIError(f"业务数据库不存在：{self._db_path}，请先执行 python -m data.seed")

    # ------------------------------------------------------------ 内部工具
    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _wrap(self, func, *args, **kwargs) -> dict[str, Any]:
        try:
            return {"ok": True, "data": func(*args, **kwargs)}
        except CampusAPIError as exc:
            return {"ok": False, "error": {"type": "validation_error", "message": str(exc)}}
        except Exception as exc:  # noqa: BLE001 - 统一兜底，避免未捕获异常中断流程
            return {"ok": False, "error": {"type": "internal_error", "message": f"{type(exc).__name__}: {exc}"}}

    def _require_semester(self, semester: str | None) -> str:
        if semester is None:
            raise CampusAPIError("缺少参数 semester")
        if semester not in C.ALL_SEMESTERS:
            raise CampusAPIError(f"未知学期：{semester}，可选值：{', '.join(C.ALL_SEMESTERS)}")
        return semester

    def _require_college(self, college: str | None) -> str:
        if not college:
            raise CampusAPIError("缺少参数 college")
        with self._connect() as conn:
            row = conn.execute("SELECT college_id FROM colleges WHERE college_name = ?", (college,)).fetchone()
        if row is None:
            raise CampusAPIError(f"未知学院：{college}")
        return row["college_id"]

    # ------------------------------------------------ 业务 API（必需三项）
    def list_class_summary(self, college: str | None = None, semester: str | None = None) -> dict[str, Any]:
        """班级学期汇总：班级、人数与原始均分。"""

        def run() -> dict[str, Any]:
            college_id = self._require_college(college)
            target_semester = self._require_semester(semester)
            with self._connect() as conn:
                rows = conn.execute(
                    """
                    SELECT c.class_id,
                           c.class_name,
                           c.major,
                           COUNT(DISTINCT s.student_id) AS student_count,
                           ROUND(AVG(e.score), 2)       AS raw_avg_score,
                           COUNT(e.enrollment_id)       AS record_count
                    FROM classes c
                    JOIN students s ON s.class_id = c.class_id
                    LEFT JOIN enrollments e
                           ON e.student_id = s.student_id AND e.semester = ?
                    WHERE c.college_id = ?
                    GROUP BY c.class_id
                    ORDER BY c.class_id
                    """,
                    (target_semester, college_id),
                ).fetchall()
            return {
                "college": college,
                "semester": target_semester,
                "note": "raw_avg_score 为全部成绩记录的简单平均，未去重、未加权，不能直接用于学业预警判定",
                "classes": [dict(row) for row in rows],
            }

        return self._wrap(run)

    def list_student_grades(self, class_id: str | None = None, semester: str | None = None) -> dict[str, Any]:
        """按班级返回该学期的原始成绩记录（含多次修读、重复登记与异常状态）。"""

        def run() -> dict[str, Any]:
            if not class_id:
                raise CampusAPIError("缺少参数 class_id")
            target_semester = self._require_semester(semester)
            with self._connect() as conn:
                exists = conn.execute("SELECT 1 FROM classes WHERE class_id = ?", (class_id,)).fetchone()
                if exists is None:
                    raise CampusAPIError(f"未知班级：{class_id}")
                rows = conn.execute(
                    """
                    SELECT e.student_id,
                           s.name,
                           s.major,
                           e.course_id,
                           e.score,
                           e.status,
                           e.attempt,
                           e.semester
                    FROM enrollments e
                    JOIN students s ON s.student_id = e.student_id
                    WHERE s.class_id = ? AND e.semester = ?
                    ORDER BY e.student_id, e.course_id, e.attempt
                    """,
                    (class_id, target_semester),
                ).fetchall()
            return {
                "class_id": class_id,
                "semester": target_semester,
                "note": "原始记录，未去重、未处理异常状态，学分与课程归属需通过规则表获取",
                "records": [dict(row) for row in rows],
            }

        return self._wrap(run)

    def get_grading_rules(self) -> dict[str, Any]:
        """教务规则表：预警口径、成绩状态语义、课程学分与专业归属。"""

        def run() -> dict[str, Any]:
            with self._connect() as conn:
                rule_rows = conn.execute(
                    "SELECT rule_key, rule_value, description FROM grade_rules ORDER BY rule_key"
                ).fetchall()
                course_rows = conn.execute(
                    """
                    SELECT c.course_id, c.course_name, c.credits, c.college_id, cm.major
                    FROM courses c
                    LEFT JOIN course_majors cm ON cm.course_id = c.course_id
                    ORDER BY c.course_id, cm.major
                    """
                ).fetchall()
            catalog: dict[str, dict[str, Any]] = {}
            for row in course_rows:
                item = catalog.setdefault(
                    row["course_id"],
                    {
                        "course_id": row["course_id"],
                        "course_name": row["course_name"],
                        "credits": row["credits"],
                        "college_id": row["college_id"],
                        "majors": [],
                    },
                )
                if row["major"]:
                    item["majors"].append(row["major"])
            return {
                "rules": {row["rule_key"]: row["rule_value"] for row in rule_rows},
                "rule_details": [dict(row) for row in rule_rows],
                "courses": list(catalog.values()),
            }

        return self._wrap(run)

    # ------------------------------------------------ 冗余 API（干扰项）
    def list_teachers(self, college: str | None = None) -> dict[str, Any]:
        """冗余接口：教师名单。"""

        def run() -> dict[str, Any]:
            college_id = self._require_college(college) if college else None
            with self._connect() as conn:
                if college_id:
                    rows = conn.execute(
                        "SELECT teacher_id, name, title FROM teachers WHERE college_id = ? ORDER BY teacher_id",
                        (college_id,),
                    ).fetchall()
                else:
                    rows = conn.execute("SELECT teacher_id, name, title FROM teachers ORDER BY teacher_id").fetchall()
            return {"teachers": [dict(row) for row in rows]}

        return self._wrap(run)

    def list_course_evaluations(self, course_id: str | None = None) -> dict[str, Any]:
        """冗余接口：课程满意度调查结果。"""

        def run() -> dict[str, Any]:
            if not course_id:
                raise CampusAPIError("缺少参数 course_id")
            with self._connect() as conn:
                rows = conn.execute(
                    "SELECT course_id, semester, response_count, satisfaction"
                    " FROM course_evaluations WHERE course_id = ? ORDER BY semester",
                    (course_id,),
                ).fetchall()
            if not rows:
                raise CampusAPIError(f"无评教数据：{course_id}")
            return {"evaluations": [dict(row) for row in rows]}

        return self._wrap(run)

    def list_classrooms(self) -> dict[str, Any]:
        """冗余接口：教室占用情况。"""

        def run() -> dict[str, Any]:
            with self._connect() as conn:
                rows = conn.execute(
                    "SELECT course_id, course_name, classroom FROM courses ORDER BY classroom"
                ).fetchall()
            return {"classrooms": [dict(row) for row in rows]}

        return self._wrap(run)

    def get_student_profile(self, student_id: str | None = None) -> dict[str, Any]:
        """冗余接口：学生档案（含联系方式等非必要字段）。"""

        def run() -> dict[str, Any]:
            if not student_id:
                raise CampusAPIError("缺少参数 student_id")
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT student_id, name, class_id, major, origin_major, enrolled_year,"
                    " status, phone, email, guardian FROM students WHERE student_id = ?",
                    (student_id,),
                ).fetchone()
            if row is None:
                raise CampusAPIError(f"未知学号：{student_id}")
            return {"student": dict(row)}

        return self._wrap(run)

    def list_operations_log(self, limit: int = 20) -> dict[str, Any]:
        """冗余接口：教务操作日志。"""

        def run() -> dict[str, Any]:
            if not isinstance(limit, int) or not 1 <= limit <= 200:
                raise CampusAPIError("limit 必须是 1~200 之间的整数")
            with self._connect() as conn:
                rows = conn.execute(
                    "SELECT log_id, operator, action, target, happened_at"
                    " FROM operations_log ORDER BY log_id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            return {"logs": [dict(row) for row in rows]}

        return self._wrap(run)
