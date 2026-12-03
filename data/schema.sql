-- 校园成绩业务库：教务、成绩、规则与冗余业务表
DROP TABLE IF EXISTS operations_log;
DROP TABLE IF EXISTS course_evaluations;
DROP TABLE IF EXISTS teachers;
DROP TABLE IF EXISTS grade_rules;
DROP TABLE IF EXISTS enrollments;
DROP TABLE IF EXISTS course_majors;
DROP TABLE IF EXISTS courses;
DROP TABLE IF EXISTS students;
DROP TABLE IF EXISTS classes;
DROP TABLE IF EXISTS colleges;

CREATE TABLE colleges (
    college_id   TEXT PRIMARY KEY,
    college_name TEXT NOT NULL
);

CREATE TABLE classes (
    class_id   TEXT PRIMARY KEY,
    class_name TEXT NOT NULL,
    college_id TEXT NOT NULL,
    major      TEXT NOT NULL,
    advisor    TEXT,
    FOREIGN KEY (college_id) REFERENCES colleges (college_id)
);

CREATE TABLE students (
    student_id    TEXT PRIMARY KEY,
    name          TEXT NOT NULL,
    class_id      TEXT NOT NULL,
    major         TEXT NOT NULL,
    origin_major  TEXT,
    enrolled_year INTEGER NOT NULL,
    status        TEXT NOT NULL DEFAULT '在读',
    phone         TEXT,
    email         TEXT,
    guardian      TEXT,
    FOREIGN KEY (class_id) REFERENCES classes (class_id)
);

CREATE TABLE courses (
    course_id   TEXT PRIMARY KEY,
    course_name TEXT NOT NULL,
    credits     REAL NOT NULL,
    college_id  TEXT,
    teacher_id  TEXT,
    classroom   TEXT,
    course_type TEXT
);

CREATE TABLE course_majors (
    course_id TEXT NOT NULL,
    major     TEXT NOT NULL,
    PRIMARY KEY (course_id, major)
);

CREATE TABLE enrollments (
    enrollment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id    TEXT NOT NULL,
    course_id     TEXT NOT NULL,
    semester      TEXT NOT NULL,
    score         REAL,
    status        TEXT NOT NULL DEFAULT '正常',
    attempt       INTEGER NOT NULL DEFAULT 1,
    exam_date     TEXT,
    seat_no       TEXT
);

CREATE TABLE grade_rules (
    rule_key    TEXT PRIMARY KEY,
    rule_value  TEXT NOT NULL,
    description TEXT NOT NULL
);

CREATE TABLE teachers (
    teacher_id TEXT PRIMARY KEY,
    name       TEXT NOT NULL,
    college_id TEXT,
    title      TEXT
);

CREATE TABLE course_evaluations (
    evaluation_id INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id     TEXT NOT NULL,
    semester      TEXT NOT NULL,
    response_count INTEGER,
    satisfaction  REAL
);

CREATE TABLE operations_log (
    log_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    operator  TEXT,
    action    TEXT,
    target    TEXT,
    happened_at TEXT
);

CREATE INDEX idx_enrollments_student_semester ON enrollments (student_id, semester);
CREATE INDEX idx_enrollments_course ON enrollments (course_id);
CREATE INDEX idx_students_class ON students (class_id);
