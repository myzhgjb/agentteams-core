# AgentTeams mini — 企业级多 Agent 协作 PR 审查系统（核心实现）

> 用 Python 标准库实现多 Agent 协作审查内核：**角色分工 / 并行审查 / Issue 分诊 / 风险升级 / 共享状态**。零第三方依赖，开箱即跑。

本项目是「GitHub 简历贡献系列」中研发提效方向的精简实现。它不追求复刻商业产品的全部能力，而是把最值得写进简历的架构内核做成一个可运行、可测试、可读懂的完整工程。

## 一、它解决什么问题

人工审 PR 的瓶颈在于：规范检查、测试覆盖、敏感路径扫描这几件事彼此独立，却串行占用 reviewer 的时间；首次贡献者的 PR 又需要额外关照。本项目的解法是让不同角色的 Agent 各司其职、并行检查，再由 communicator 统一升级通知。

| 痛点 | 本项目的解法 |
| --- | --- |
| 单个 reviewer 要同时看规范、测试、安全 | `AgentTeam` 注册 4 类角色，`ReviewPipeline` 三路并行审查 |
| PR 元数据散落，无法判断是否该升级 | `PRTask` 记录首次贡献者、变更文件、CI 状态 |
| 审查结论不可解释 | 每条 `ReviewComment` 带文件、行号、严重级别、提出者 |
| Issue 没人打标签排优先级 | `IssueTriage` 关键词打分，输出分类/标签/P0-P3 |
| 多 Agent 同时认领同一任务 | `TeamState.claim()` 加锁认领，冲突直接拒绝 |

## 二、核心架构

```
                    ┌──────────────────────────────────┐
   3 个 PR 到达      │  AgentTeam（4 角色注册与职责表）    │
   ───────────────► │  reviewer / ci-watcher / triage   │
                    │  / communicator                   │
                    └────────────┬─────────────────────┘
                                 │
              ┌──────────────────┼───────────────────┐
              ▼                  ▼                   ▼
       ReviewPipeline       IssueTriage          Escalation
       ├ 规范检查           ├ 关键词打分           ├ 首次贡献者
       ├ 测试覆盖检查       ├ 分类 + 标签          ├ 敏感路径
       └ 安全扫描（并行）    └ P0-P3 优先级         └ 严重评论 → P0
              │                  │                   │
              └──────────────────┼───────────────────┘
                                 ▼
                     TeamState（加锁共享）
                  claim / events / reports / notifications
```

关键设计：

- **角色与能力解耦**：`Agent` 只持有角色、职责、技能；具体审查逻辑放在流水线里，新增检查器不用改角色定义。
- **真并行**：三条检查线通过 `ThreadPoolExecutor(max_workers=3)` 并发执行，各自把评论写入列表后汇总。
- **风险可量化**：`info=0 / warning=2 / critical=4`，累计成 `risk_score`；出现 critical 即 `block`。
- **状态同步**：`TeamState` 用 `RLock` 保护 `claim/events/reports/notifications`，`claim()` 冲突时返回 `False`，流水线据此抛错，避免重复审查。
- **升级策略**：首次贡献者、敏感路径、严重评论、CI 失败任一命中就通知 `@maintainer`。

## 三、目录结构

```
agentteams/
├── src/
│   ├── __init__.py
│   ├── models.py      # PRTask / ReviewComment / ReviewReport / Issue / Notification
│   ├── state.py       # TeamState：加锁认领、事件流、报告与通知归档
│   ├── agents.py      # Agent 与 AgentTeam：角色注册和职责表
│   ├── review.py      # ReviewPipeline：三路并行审查与风险评分
│   ├── triage.py      # IssueTriage：关键词分类与优先级
│   ├── escalation.py  # Escalation：升级判定与人工通知
│   └── cli.py         # 命令行演示入口
├── tests/
│   ├── test_agentteams.py   # 15 项单元测试
│   └── make_screenshots.py  # 截图生成脚本
├── screenshots/
│   ├── 01-cli-demo.png
│   └── 02-unit-tests.png
└── README.md
```

## 四、运行过程（本人实测，Windows + Python 3.13）

### 环境要求

仅需 Python 3.8+，不需要 pip 安装任何依赖；生成截图时才需要 Pillow（可选）。

### 步骤 1：运行核心演示

```bash
cd agentteams
python -m src.cli demo
```

实际输出见截图 `screenshots/01-cli-demo.png`：

![CLI 演示](screenshots/01-cli-demo.png)

演示依次验证四件事：

1. **团队编成**：reviewer / ci-watcher / triage / communicator 四个常驻角色及职责
2. **并行审查**：3 个 PR 到达，每条报告给出 `verdict`、风险分、评论条数与耗时；PR #101 因支付敏感路径被 block，PR #102 因 CI 失败 + 鉴权路径被 block
3. **风险升级**：命中首次贡献者/敏感路径的 PR 发出 P0 通知到 `#engineering`
4. **分诊与看板**：Issue 自动分类为 bug/P1、docs/P3，最终输出报告数、事件数、通知数、高风险 PR 列表

### 步骤 2：运行单元测试

```bash
python -m unittest discover -s tests -v
```

实际输出见截图 `screenshots/02-unit-tests.png`：

![单元测试](screenshots/02-unit-tests.png)

15 项测试覆盖角色注册、事件记录、PR 标记、并行审查、评论格式、风险评分、认领冲突、Issue 三类分类、升级触发与状态快照，全部通过：

```
Ran 15 tests in 0.008s

OK
```

### 步骤 3：直接调用 API

```bash
python -c "from src.state import TeamState; from src.agents import AgentTeam; from src.triage import IssueTriage; from src.models import Issue; t=IssueTriage(AgentTeam(TeamState())); print(t.classify(Issue(1,'token 泄露风险','请检查')))"
```

实测输出：

```
TriageResult(issue_number=1, category='security', labels=['security', 'needs-review', 'triage:auto'], priority='P0', confidence=0.8)
```

说明安全关键词命中后自动压过其他类别，直接升级为 P0。

### 步骤 4：重新生成截图（可选）

```bash
pip install pillow
python tests/make_screenshots.py
```

脚本用 `C:/Windows/Fonts/msyh.ttc` 微软雅黑渲染，捕获真实 `unittest -v` 输出（含 stderr），生成两张 PNG 到 `screenshots/`。

## 五、和原版商业产品的差距

这是教学向精简实现，刻意省略了：真实 GitHub App Webhook 接入、LLM 驱动的语义审查、持久化数据库、分布式 Agent 调度、权限与租户隔离、Web UI。保留的是最核心的设计思想——**角色分工 + 并行检查 + 可解释风险 + 人工升级闸门**。`src/` 约 500 行有效代码，适合作为多 Agent 工程类项目的入口。

## 六、许可

MIT — 可自由使用、修改、商用。
