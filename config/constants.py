"""业务规则、阈值与奖励配置的统一入口。

所有可调参数集中在此，修改后无需改动业务逻辑代码。
"""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "campus.db"

# ---------------------------------------------------------------- 任务场景
TARGET_COLLEGE = "计算机学院"
TARGET_SEMESTER = "2025-2026-1"
ALL_SEMESTERS = ("2024-2025-1", "2024-2025-2", "2025-2026-1")

# ---------------------------------------------------------------- 预警口径
PASS_LINE = 60.0
WARNING_AVG_THRESHOLD = 60.0
WARNING_FAILED_CREDITS_THRESHOLD = 10.0
MIN_VALID_COURSES = 3

# ---------------------------------------------------------------- 成绩状态
STATUS_NORMAL = "正常"
STATUS_DELAYED = "缓考"
STATUS_ABSENT = "缺考"
STATUS_CHEATING = "舞弊"

EXCLUDED_STATUSES = (STATUS_DELAYED, STATUS_ABSENT)
ZERO_SCORE_STATUSES = (STATUS_CHEATING,)

# ---------------------------------------------------------------- 输出格式
OUTPUT_STUDENT_FIELDS = (
    "student_id",
    "name",
    "weighted_avg",
    "failed_credits",
    "data_insufficient",
)
SORT_PRIMARY = "failed_credits"
SORT_SECONDARY = "student_id"

# ---------------------------------------------------------------- 奖励配置
REWARD_F1_WEIGHT = 1.0
REWARD_FIELD_WEIGHT = 1.0
AVG_SCORE_TOLERANCE = 0.01
CREDITS_TOLERANCE = 1e-6
ORDER_BONUS_WEIGHT = 0.0

# ---------------------------------------------------------------- 数据生成
SEED = 20251203
