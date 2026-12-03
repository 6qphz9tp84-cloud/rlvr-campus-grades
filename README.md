# RLVR 任务：校园成绩 · 学业预警分析

> **所选题目：题目一 —— 复杂业务分析 RLVR 任务构建**
> 场景方向：校园成绩

一个可被 RL 训练框架直接集成的单场景 RLVR 任务单元：智能体只能通过业务 API 交互，验证引擎根据最终结果输出 0~1 的客观奖励。

---

## 1. 项目用途

给定「某学院某学期的学业预警名单」这一自然语言需求，智能体需要：

1. 调用业务 API 获取班级范围、原始成绩记录与教务规则；
2. 跨接口关联（课程学分、课程专业归属来自规则表，成绩来自成绩接口）；
3. 处理隐藏业务约束（重修取高、状态剔除、舞弊记零、专业过滤、去重、学分加权）；
4. 输出结构化 JSON，由验证引擎计算奖励。

验证器**不检查调用轨迹**，只依据最终结果与标准答案的偏差给出奖励。

---

## 2. 目录结构

```
rlvr-campus-grades/
├── README.md                  # 本文件
├── requirements.txt           # 依赖声明
├── Dockerfile                 # 镜像构建（构建期自动生成数据）
├── .dockerignore
├── .gitignore
├── config/
│   ├── __init__.py
│   ├── constants.py           # 全部规则、阈值、奖励权重集中管理
│   └── task.py                # 任务的自然语言定义与输出 Schema
├── data/
│   ├── __init__.py
│   ├── schema.sql             # 业务库表结构（含冗余表）
│   └── seed.py                # 确定性数据生成（python -m data.seed）
├── env/
│   ├── __init__.py
│   └── campus_api.py          # 业务查询 API（智能体唯一数据入口）
├── verifier/
│   ├── __init__.py            # 对外只暴露 compute_reward / explain
│   ├── ground_truth.py        # 独立重算标准答案
│   └── reward.py              # 奖励计算
├── examples/
│   └── run_demo.py            # 正确 / 错误 / 格式错误 三个场景
├── tests/
│   └── test_reward.py         # 奖励函数单元测试
└── docs/
    └── TASK_DESIGN.md         # 完整设计说明
```

---

## 3. 本地运行

```bash
# 1. 安装依赖（仅测试需要第三方包，业务代码全部使用标准库）
pip install -r requirements.txt

# 2. 生成业务数据（确定性，固定随机种子）
python -m data.seed

# 3. 运行调用样例（训练 Harness 的调用方式参考）
python -m examples.run_demo

# 4. 运行测试
python -m pytest tests -q
```

> Python 3.10+ 即可（用到 `X | None` 类型语法）。实测环境 Python 3.12.0。

---

## 4. Docker 构建与启动

```bash
# 构建（构建期自动生成业务数据，无需手工准备）
docker build -t rlvr-campus-grades:latest .

# 启动：容器启动后自动运行调用样例，打印各场景验证结果
docker run --rm rlvr-campus-grades:latest
```

**挂载方式**（供训练框架加载环境与验证模块）：

```bash
docker run --rm \
  -v "$(pwd):/app" -w /app -e PYTHONPATH=/app \
  python:3.12-slim python -m examples.run_demo
```

实测该方式可正常 import `env` 与 `verifier` 并计算奖励。

---

## 5. 业务 API 定义

全部为 `env.campus_api.CampusAPI` 的类方法，无 HTTP 服务。统一返回
`{"ok": True, "data": ...}` 或 `{"ok": False, "error": {"type", "message"}}`，异常不会外抛。

### 必需接口（完成任务至少需要三个）

| 方法 | 参数 | 返回要点 | 必要性 |
|---|---|---|---|
| `list_class_summary(college, semester)` | 学院名、学期 | 班级列表、人数、`raw_avg_score`（简单平均，**不足以判定预警**） | 确定学院下的班级范围 |
| `list_student_grades(class_id, semester)` | 班级号、学期 | 原始成绩记录：`student_id/name/major/course_id/score/status/attempt`，**不含学分与课程专业归属** | 唯一的成绩来源 |
| `get_grading_rules()` | 无 | 预警阈值、状态语义、课程学分、课程→专业映射 | 唯一的规则与学分来源 |

### 冗余接口（干扰项，非必需）

| 方法 | 说明 |
|---|---|
| `list_teachers(college)` | 教师名单 |
| `list_course_evaluations(course_id)` | 课程满意度 |
| `list_classrooms()` | 教室占用 |
| `get_student_profile(student_id)` | 学生档案（含手机、邮箱、监护人等噪声字段） |
| `list_operations_log(limit)` | 教务操作日志 |

数据库连接由 `CampusAPI` 内部持有，不对外暴露，智能体无法直接查询 SQLite。

---

## 6. 任务输入与输出

**任务（自然语言输入）**

任务提示词由 `config/task.py` 的 `TASK_PROMPT` 统一定义，训练 Harness 直接读取该常量即可：

```
请统计「计算机学院」在 2025-2026-1 学期需要学业预警的学生名单，
给出每名学生的学分加权平均分、不及格学分，并标注有效课程数是否不足。
```

验证器会从需求文本中解析学院与学期（命中 `colleges` 表与 `ALL_SEMESTERS` 时覆盖默认值），因此同一套代码可评估不同学院/学期的作答。

**输出格式**

```json
{
  "students": [
    {
      "student_id": "计科20230340",
      "name": "吕平",
      "weighted_avg": 46.18,
      "failed_credits": 16.0,
      "data_insufficient": false
    }
  ]
}
```

排序要求：`failed_credits` 降序，同分按 `student_id` 升序。

**成功判定**：与标准答案的学生集合、`weighted_avg`、`failed_credits`、`data_insufficient` 一致时奖励为 1.0。

---

## 7. 典型执行路径

| 步骤 | 调用 | 目标 | 返回数据 | 与后续步骤的依赖 |
|---|---|---|---|---|
| 1 | `get_grading_rules()` | 取得阈值、状态语义、课程学分与专业归属 | `rules`、`courses[{course_id, credits, majors}]` | 第 2 步算加权分需要学分；第 3 步过滤专业课程需要 `majors` |
| 2 | `list_class_summary("计算机学院", "2025-2026-1")` | 取得该学院本学期全部班级号 | `classes[{class_id, ...}]` | 第 3 步按班级号逐个取成绩 |
| 3 | `list_student_grades(class_id, semester)` × N | 取得原始成绩记录 | `records[{student_id, major, course_id, score, status, attempt}]` | 与第 1 步的 `courses` 关联后才能计算加权分与不及格学分 |

**为什么三步都不可省**

- 去掉步骤 1：没有学分无法加权，没有 `majors` 无法排除转专业学生的原专业课程，也无法得知阈值；
- 去掉步骤 2：`list_student_grades` 只能按班级调用，不知道班级号就无法取数；
- 去掉步骤 3：没有任何成绩数据。

**隐藏约束（题面不写，需从规则表与数据推导）**

| 约束 | 数据表现 | 若不处理的后果 |
|---|---|---|
| 重修取最高分 | 同一学生同一课程存在 `attempt=1/2` 两行 | 取错分数导致加权分偏差 |
| 缓考 / 缺考不计入 | `status='缓考'/'缺考'`，`score` 为 NULL | 拉低分母或抬高分母 |
| 舞弊记 0 分但仍计入 | `status='舞弊'`，`score` 为 NULL | 漏算不及格学分 |
| 学分加权而非简单平均 | 课程学分为 2/3/3/4 | 名单与分数双双偏离 |
| 转专业只看现专业课程 | 转专业学生存在原专业（英语）课程记录 | 误纳入低分课程，虚增预警人数 |
| 重复登记需去重 | 同一课程存在完全重复行 | 重复计入学分 |
| 有效课程数 < 3 标记 | 部分学生仅 1~2 条有效记录 | `data_insufficient` 字段错误 |

---

## 8. 奖励计算逻辑

核心入口：

```python
from verifier import compute_reward

reward = compute_reward(requirement: str, answer: str | dict) -> float   # 0.0 ~ 1.0
```

计算方式（**连续 F1 × 字段正确率**）：

```
P = |预测 ∩ 标准| / |预测|
R = |预测 ∩ 标准| / |标准|
F1 = 2PR / (P + R)

field_acc = mean over (预测 ∩ 标准) of mean(
    |weighted_avg 偏差| <= 0.01,
    |failed_credits 偏差| <= 1e-6,
    data_insufficient 是否一致
)

reward = F1 × field_acc
```

特性：

- **需求驱动范围**：`explain()` 先从 `requirement` 文本解析学院与学期，再重算该范围的标准答案；未命中时回退到 `config/constants.py` 的默认值。
- **只依赖最终结果**，与调用次数、顺序、形式无关；同一答案重复提交奖励不变。
- **连续可导**：漏报、误报、分数偏差都会平滑降低奖励。
- **零外抛**：任何异常（含非法 JSON）都返回 0.0，不会中断训练循环。
- **不调用大模型**，纯规则计算。

相关阈值集中在 `config/constants.py`：`AVG_SCORE_TOLERANCE`、`CREDITS_TOLERANCE`、
`REWARD_F1_WEIGHT`、`REWARD_FIELD_WEIGHT`、`ORDER_BONUS_WEIGHT`。

---

## 9. 训练集成调用方式

```python
from env.campus_api import CampusAPI          # 环境
from config.task import TASK_PROMPT           # 任务提示（Harness 读取）
from verifier import compute_reward           # 奖励信号

api = CampusAPI()                             # 内部持有 DB 连接，不暴露给智能体

# 智能体只拿到 api 的方法，自行决定调用顺序
observation = api.list_class_summary(college="计算机学院", semester="2025-2026-1")

# ……智能体完成分析与作答……

reward = compute_reward(requirement=TASK_PROMPT, answer=agent_output)
```

需要中间过程信息时可用 `verifier.explain(...)` 返回明细（F1、字段正确率、漏报/误报列表）。

---

## 10. 实测结果

`docker run --rm rlvr-campus-grades:latest`（Python 3.12.0 宿主 / 容器内 python:3.12-slim）：

| 场景 | 提交条数 | 标准答案 | F1 | 字段正确率 | 奖励 |
|---|---|---|---|---|---|
| 正确结果（完整三步 + 全部约束） | 62 | 62 | 1.0000 | 1.0000 | **1.0000** |
| 错误结果（简单平均、忽略异常状态、不区分专业） | 44 | 62 | 0.8113 | 0.3256 | **0.2642** |
| 格式错误（非 JSON 文本） | 0 | 62 | 0.0000 | 0.0000 | **0.0000** |

数据规模：480 名学生、8,007 条成绩记录，目标范围（计算机学院 2025-2026-1）1,327 条记录。

测试：`python -m pytest tests -q` → **7 passed**。

---

## 11. 复现与验收步骤

```bash
# 1. 构建
docker build -t rlvr-campus-grades:latest .

# 2. 启动，应直接看到三个场景的奖励输出
docker run --rm rlvr-campus-grades:latest

# 3. 确认关键断言
#    - 场景一 reward = 1.0
#    - 场景二 reward ∈ (0, 1)
#    - 场景三 reward = 0.0

# 4. 挂载方式验证
docker run --rm -v "$(pwd):/app" -w /app -e PYTHONPATH=/app \
  python:3.12-slim python -c "from verifier import compute_reward; print(compute_reward('t',''))"
# 期望输出 0.0
```

均可离线复现：数据由 `data/seed.py` 以固定随机种子生成，无需外部下载。

---

## 12. 已知限制与取舍

| 项 | 说明 |
|---|---|
| 单场景 | 只实现一个学院一个学期的预警任务；`config/constants.py` 中的 `TARGET_COLLEGE` / `TARGET_SEMESTER` 可切换范围 |
| 排序不计分 | 输出要求按 `failed_credits` 排序，但奖励只比较集合与字段，`ORDER_BONUS_WEIGHT` 默认 0，可按需开启 |
| 样本量约束的落点 | 题面中「剔除样本量不足的对象」在本题落到学生维度（有效课程数 < 3 标记 `data_insufficient` 并保留），未对班级维度做剔除，因为最终答案不涉及班级级指标 |
| 数据为合成数据 | 姓名、学号、成绩均由固定种子生成，仅用于训练环境，不含真实学生信息 |
| 阈值硬编码于配置 | 阈值同时写入 `grade_rules` 表供智能体读取，单一来源为 `config/constants.py`，修改后需重新 `python -m data.seed` |
