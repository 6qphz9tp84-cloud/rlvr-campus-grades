"""任务的自然语言定义。

训练 Harness 应从这里读取任务提示，而不是从样例脚本中获取。
"""

from config import constants as C

TASK_PROMPT = (
    f"请统计「{C.TARGET_COLLEGE}」在 {C.TARGET_SEMESTER} 学期需要学业预警的学生名单，"
    "给出每名学生的学分加权平均分、不及格学分，并标注有效课程数是否不足。"
    '输出 JSON：{"students": [{"student_id", "name", "weighted_avg", "failed_credits", "data_insufficient"}]}，'
    "按 failed_credits 降序、同学分按学号升序。"
)

OUTPUT_SCHEMA = {
    "students": [
        {
            "student_id": "str",
            "name": "str",
            "weighted_avg": "float, 保留两位小数",
            "failed_credits": "float, 保留两位小数",
            "data_insufficient": "bool",
        }
    ]
}
