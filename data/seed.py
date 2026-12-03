"""生成确定性的校园成绩业务数据。

用法：
    python -m data.seed
"""

from __future__ import annotations

import random
import sqlite3
from pathlib import Path

from config import constants as C

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"

COLLEGE_SPECS = [
    ("C01", "计算机学院", [("计算机科学与技术", "计科", 3), ("软件工程", "软工", 3)]),
    ("C02", "外国语学院", [("英语", "英语", 3)]),
    ("C03", "机械工程学院", [("机械设计制造及其自动化", "机械", 3)]),
]

COURSE_NAMES = {
    "计算机科学与技术": ["数据结构", "操作系统", "计算机网络", "数据库系统", "编译原理", "离散数学", "概率论", "算法设计"],
    "软件工程": ["软件体系结构", "软件测试", "人机交互", "需求工程", "数据结构", "算法设计", "Web 开发", "项目管理"],
    "英语": ["高级英语", "英美文学", "语言学导论", "翻译理论", "英语写作", "跨文化交际"],
    "机械设计制造及其自动化": ["理论力学", "材料力学", "机械原理", "机械设计", "工程制图", "液压传动"],
}

CREDIT_POOL = (2.0, 3.0, 3.0, 4.0)
SURNAMES = list("赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华")
GIVEN = ["伟", "芳", "娜", "敏", "静", "丽", "强", "磊", "洋", "艳", "勇", "军", "杰", "娟", "涛", "明", "超", "霞", "平", "刚"]

STUDENTS_PER_CLASS = 40
COURSES_PER_STUDENT = 5
TRANSFER_STUDENTS = 8


def _make_name(rng: random.Random, used: set[str]) -> str:
    for _ in range(500):
        candidate = rng.choice(SURNAMES) + rng.choice(GIVEN)
        if candidate not in used:
            used.add(candidate)
            return candidate
    return rng.choice(SURNAMES) + rng.choice(GIVEN) + str(len(used))


def _clamp(value: float, low: float = 0.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


def build(db_path: Path | str | None = None) -> Path:
    db_path = Path(db_path or C.DB_PATH)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()

    rng = random.Random(C.SEED)
    conn = sqlite3.connect(db_path)
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))

    used_names: set[str] = set()
    colleges: list[tuple] = []
    classes: list[tuple] = []
    students: list[tuple] = []
    courses: list[tuple] = []
    course_majors: list[tuple] = []
    teachers: list[tuple] = []

    major_courses: dict[str, list[str]] = {}
    class_major: dict[str, str] = {}
    class_college: dict[str, str] = {}
    teacher_seq = 0

    for college_id, college_name, major_specs in COLLEGE_SPECS:
        colleges.append((college_id, college_name))
        for major, prefix, class_count in major_specs:
            ids: list[str] = []
            for index, course_name in enumerate(COURSE_NAMES[major], start=1):
                course_id = f"{prefix}-{index:02d}"
                credits = CREDIT_POOL[(index - 1) % len(CREDIT_POOL)]
                teacher_seq += 1
                teacher_id = f"T{teacher_seq:03d}"
                teachers.append((teacher_id, _make_name(rng, used_names), college_id, rng.choice(["讲师", "副教授", "教授"])))
                courses.append((
                    course_id,
                    course_name,
                    credits,
                    college_id,
                    teacher_id,
                    f"{rng.randint(1, 4)}-{rng.randint(101, 420)}",
                    "必修",
                ))
                course_majors.append((course_id, major))
                ids.append(course_id)
            major_courses[major] = ids

            for k in range(1, class_count + 1):
                class_id = f"{prefix}{2023}{k:02d}"
                classes.append((class_id, f"{major}2023级{k}班", college_id, major, _make_name(rng, used_names)))
                class_major[class_id] = major
                class_college[class_id] = college_id

    ability: dict[str, float] = {}
    by_class: dict[str, list[str]] = {}
    for class_id, _, college_id, major, _ in classes:
        members: list[str] = []
        for index in range(1, STUDENTS_PER_CLASS + 1):
            student_id = f"{class_id}{index:02d}"
            name = _make_name(rng, used_names)
            level = _clamp(rng.gauss(74, 11), 40.0, 95.0)
            if rng.random() < 0.16:
                level = _clamp(rng.gauss(48, 6), 30.0, 56.0)
            students.append((
                student_id,
                name,
                class_id,
                major,
                None,
                2023,
                "在读",
                f"1{rng.randint(3000000000, 3999999999)}",
                f"{student_id.lower()}@campus.edu.cn",
                _make_name(rng, used_names),
            ))
            ability[student_id] = level
            members.append(student_id)
        by_class[class_id] = members

    transfer_ids: list[str] = []
    computer_classes = [c for c in by_class if class_college[c] == "C01"]
    candidates = sorted({sid for cid in computer_classes for sid in by_class[cid]})
    rng.shuffle(candidates)
    for student_id in candidates[:TRANSFER_STUDENTS]:
        transfer_ids.append(student_id)
    students = [row[:4] + ("英语" if row[0] in transfer_ids else None,) + row[5:] for row in students]

    low_course_load = set(rng.sample([s for s in candidates if s not in transfer_ids][:60], 6))

    enrollments: list[tuple] = []
    for semester in C.ALL_SEMESTERS:
        for class_id, members in by_class.items():
            major = class_major[class_id]
            pool = major_courses[major]
            for student_id in members:
                if semester == C.TARGET_SEMESTER and student_id in low_course_load:
                    chosen = rng.sample(pool, 2)
                else:
                    chosen = rng.sample(pool, COURSES_PER_STUDENT)
                for course_id in chosen:
                    score = _clamp(ability[student_id] + rng.gauss(0, 9))
                    status = C.STATUS_NORMAL
                    stored: float | None = round(score, 1)
                    roll = rng.random()
                    if roll < 0.07:
                        status = rng.choice(C.EXCLUDED_STATUSES)
                        stored = None
                    elif roll < 0.10:
                        status = C.STATUS_CHEATING
                        stored = None
                    exam_date = f"{semester.split('-')[0]}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"
                    enrollments.append((
                        student_id, course_id, semester, stored, status, 1,
                        exam_date, f"{rng.randint(1, 60):02d}",
                    ))
                    if status == C.STATUS_NORMAL and rng.random() < 0.10:
                        retake = _clamp(score + rng.gauss(3, 6))
                        enrollments.append((
                            student_id, course_id, semester, round(retake, 1), C.STATUS_NORMAL, 2,
                            exam_date, f"{rng.randint(1, 60):02d}",
                        ))
                    if rng.random() < 0.02:
                        enrollments.append((
                            student_id, course_id, semester, stored, status, 1,
                            exam_date, f"{rng.randint(1, 60):02d}",
                        ))

    foreign_pool = major_courses["英语"]
    for student_id in transfer_ids:
        for course_id in rng.sample(foreign_pool, 2):
            enrollments.append((
                student_id, course_id, C.TARGET_SEMESTER,
                round(_clamp(rng.gauss(42, 8)), 1), C.STATUS_NORMAL, 1,
                "2025-06-15", f"{rng.randint(1, 60):02d}",
            ))

    conn.executemany("INSERT INTO colleges VALUES (?, ?)", colleges)
    conn.executemany("INSERT INTO classes VALUES (?, ?, ?, ?, ?)", classes)
    conn.executemany("INSERT INTO students VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", students)
    conn.executemany("INSERT INTO courses VALUES (?, ?, ?, ?, ?, ?, ?)", courses)
    conn.executemany("INSERT INTO course_majors VALUES (?, ?)", course_majors)
    conn.executemany("INSERT INTO teachers VALUES (?, ?, ?, ?)", teachers)
    conn.executemany(
        "INSERT INTO enrollments (student_id, course_id, semester, score, status, attempt, exam_date, seat_no)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        enrollments,
    )

    rules = [
        ("pass_line", str(C.PASS_LINE), "及格线，低于该分数记为不及格"),
        ("warning_avg_threshold", str(C.WARNING_AVG_THRESHOLD), "学分加权平均分低于该值触发学业预警"),
        ("warning_failed_credits_threshold", str(C.WARNING_FAILED_CREDITS_THRESHOLD), "不及格学分累计达到该值触发学业预警"),
        ("warning_logic", "满足任一条即预警", "加权平均分与不及格学分两条规则取并集"),
        ("min_valid_courses", str(C.MIN_VALID_COURSES), "有效课程数低于该值需标记 data_insufficient"),
        ("excluded_statuses", ",".join(C.EXCLUDED_STATUSES), "这些状态不计入统计"),
        ("zero_score_statuses", ",".join(C.ZERO_SCORE_STATUSES), "这些状态按 0 分计入统计"),
        ("retake_policy", "取最高分", "同一课程多次修读时按最高分计入"),
        ("duplicate_policy", "按课程去重", "同一学期同一课程重复记录需去重"),
        ("major_course_policy", "仅统计学生当前专业所属课程", "转专业学生只统计现专业课程，原专业课程不计"),
        ("weighting", "按课程学分加权", "学分加权平均分，不是简单算术平均"),
        ("scope", "学院 + 学期", "统计范围限定为指定学院与指定学期"),
    ]
    conn.executemany("INSERT INTO grade_rules VALUES (?, ?, ?)", rules)

    evaluations = [
        (course_id, semester, rng.randint(20, 180), round(rng.uniform(3.2, 4.9), 2))
        for course_id, _, _, _, _, _, _ in courses
        for semester in C.ALL_SEMESTERS
    ]
    conn.executemany("INSERT INTO course_evaluations (course_id, semester, response_count, satisfaction) VALUES (?, ?, ?, ?)", evaluations)

    logs = [
        (rng.choice(["教务处", "系统", "辅导员"]), rng.choice(["导入成绩", "修正成绩", "同步选课", "导出报表"]),
         rng.choice([c[0] for c in classes]), f"{rng.randint(2025, 2026)}-0{rng.randint(1, 9)}-1{rng.randint(0, 9)}")
        for _ in range(200)
    ]
    conn.executemany("INSERT INTO operations_log (operator, action, target, happened_at) VALUES (?, ?, ?, ?)", logs)

    conn.commit()
    conn.close()
    return db_path


def main() -> None:
    path = build()
    conn = sqlite3.connect(path)
    students = conn.execute("SELECT COUNT(*) FROM students").fetchone()[0]
    enrollments = conn.execute("SELECT COUNT(*) FROM enrollments").fetchone()[0]
    target = conn.execute(
        "SELECT COUNT(*) FROM enrollments e JOIN students s ON s.student_id = e.student_id"
        " JOIN classes c ON c.class_id = s.class_id WHERE c.college_id = 'C01' AND e.semester = ?",
        (C.TARGET_SEMESTER,),
    ).fetchone()[0]
    conn.close()
    print(f"database : {path}")
    print(f"students : {students}")
    print(f"records  : {enrollments} (target scope: {target})")


if __name__ == "__main__":
    main()
