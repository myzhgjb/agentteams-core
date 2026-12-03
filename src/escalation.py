"""升级机制：首次贡献者或高风险 PR 通知人工介入。"""

from __future__ import annotations

from .agents import AgentTeam
from .models import Notification, PRTask, ReviewReport
from .state import TeamState


class Escalation:
    """决定是否升级、由 communicator 发出通知。"""

    def __init__(self, team: AgentTeam, state: TeamState | None = None,
                 channel: str = "#engineering"):
        self.team = team
        self.state = state or team.state
        self.channel = channel
        if not team.has("communicator"):
            raise ValueError("团队缺少 communicator 角色")

    def should_escalate(self, pr: PRTask, report: ReviewReport) -> tuple[bool, list[str]]:
        """返回 (是否升级, 升级原因列表)。"""
        reasons: list[str] = []
        if pr.first_time_contributor:
            reasons.append("首次贡献者")
        if pr.touches_sensitive:
            reasons.append("敏感路径变更")
        if report.high_risk:
            reasons.append(f"存在严重级别评论({report.risk_score}分)")
        if pr.ci_passed is False:
            reasons.append("CI 未通过")
        return bool(reasons), reasons

    def escalate(self, pr: PRTask, report: ReviewReport,
                 reasons: list[str]) -> Notification:
        """发出升级通知并记录到共享状态。"""
        level = "P0" if report.high_risk else "P1"
        message = (
            f"PR #{pr.number} '{pr.title}' 需人工介入：{'；'.join(reasons)}。"
            f"结论 {report.verdict}，审查 {len(report.comments)} 条。"
        )
        notification = Notification(
            channel=self.channel,
            target="@maintainer",
            level=level,
            message=message,
        )
        self.team.get("communicator").log("escalate", f"PR #{pr.number} 已升级 {level}")
        self.state.notify(notification)
        return notification
