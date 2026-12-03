"""CLI 演示：3 个 PR 到达 → 多 Agent 并行审查 → 高风险升级 → 报告与看板。

用法：
  python -m src.cli demo
"""

from __future__ import annotations

import sys

from .agents import AgentTeam
from .escalation import Escalation
from .models import Issue, PRTask
from .review import ReviewPipeline
from .state import TeamState
from .triage import IssueTriage


def demo() -> None:
    print("=" * 60)
    print("AgentTeams mini - 多 Agent 协作 PR 审查演示")
    print("=" * 60)

    state = TeamState()
    team = AgentTeam(state)

    print("\n[1] 团队编成：4 个常驻角色")
    for member in team.roster():
        print(f"  {member['role']:<13} {member['name']:<13} {member['duty']}")

    pipeline = ReviewPipeline(team, state)
    escalation = Escalation(team, state)

    prs = [
        PRTask(101, "新增支付回调接口", "alice",
               ["src/payment/webhook.py", "tests/test_webhook.py"],
               first_time_contributor=True),
        PRTask(102, "修复登录超时", "bob",
               ["src/auth/login.py"], ci_passed=False),
        PRTask(103, "补充 README 文档", "carol", ["README.md"]),
    ]

    print("\n[2] 3 个 PR 到达，三路 Agent 并行审查")
    for pr in prs:
        report = pipeline.run(pr)
        first = "新贡献者" if pr.first_time_contributor else "老贡献者"
        print(f"  PR #{pr.number} {pr.title} ({first}, {len(pr.files)} 个文件)")
        print(f"    结论={report.verdict} 风险分={report.risk_score} "
              f"评论={len(report.comments)}条 耗时={report.duration_ms:.1f}ms")
        for comment in report.comments[:2]:
            print(f"    - {comment.format()[:72]}")
        should, reasons = escalation.should_escalate(pr, report)
        if should:
            notice = escalation.escalate(pr, report, reasons)
            print(f"    ! 升级 {notice.level} → {notice.channel} {'；'.join(reasons)[:32]}")

    print("\n[3] Issue 自动分诊")
    triage = IssueTriage(team, state)
    issues = [
        Issue(10, "登录接口偶发 500 错误", "高峰期出现连接超时，需要复现"),
        Issue(11, "README 文档缺少中文说明", "补充安装说明"),
    ]
    for issue in issues:
        result = triage.apply(issue, triage.classify(issue))
        print(f"  Issue #{issue.number} → {result.category}/{result.priority} "
              f"置信度={result.confidence} [{' '.join(result.labels)}]")

    print("\n[4] 全局看板快照")
    snap = state.snapshot()
    print(f"  已归档报告={snap['reports']} 事件={snap['events']} "
          f"通知={snap['notifications']}")
    print(f"  高风险 PR={snap['high_risk_prs']} 活跃占用={snap['active_claims']}")
    for note in state.notifications:
        print(f"  [{note.level}] {note.channel} → {note.target}: {note.message[:40]}")


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "demo"
    if cmd == "demo":
        demo()
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
