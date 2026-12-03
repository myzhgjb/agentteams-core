"""Issue 自动分诊：关键词打分 → 分类、打标签、定优先级。"""

from __future__ import annotations

from .agents import AgentTeam
from .models import Issue, TriageResult
from .state import TeamState

# 规则按"命中次数"打分；安全类命中时强制最高优先级
RULES = [
    {
        "category": "security",
        "keywords": ("安全", "漏洞", "泄露", "cve", "auth", "token", "secret"),
        "labels": ["security", "needs-review"],
        "priority": "P0",
    },
    {
        "category": "bug",
        "keywords": ("bug", "错误", "崩溃", "报错", "异常", "失败", "crash"),
        "labels": ["bug", "needs-repro"],
        "priority": "P1",
    },
    {
        "category": "feature",
        "keywords": ("feature", "需求", "支持", "新增", "建议", "希望"),
        "labels": ["enhancement"],
        "priority": "P2",
    },
    {
        "category": "docs",
        "keywords": ("文档", "readme", "docs", "说明", "拼写"),
        "labels": ["documentation", "good-first-issue"],
        "priority": "P3",
    },
    {
        "category": "question",
        "keywords": ("question", "如何", "怎么", "咨询", "请教"),
        "labels": ["question"],
        "priority": "P3",
    },
]


class IssueTriage:
    """分诊 Agent 的实现：纯规则驱动，结果可解释。"""

    def __init__(self, team: AgentTeam, state: TeamState | None = None):
        self.team = team
        self.state = state or team.state
        if not team.has("triage"):
            raise ValueError("团队缺少 triage 角色")

    def classify(self, issue: Issue) -> TriageResult:
        text = f"{issue.title} {issue.body}".lower()
        best = None
        best_hits = 0
        for rule in RULES:
            hits = sum(text.count(keyword) for keyword in rule["keywords"])
            if hits > best_hits:
                best, best_hits = rule, hits
        if best is None:
            return TriageResult(issue.number, "other", ["needs-triage"], "P2", 0.5)

        # 安全类只要命中一次，就压过其他类别，升级为 P0
        security_hits = sum(
            text.count(k) for k in RULES[0]["keywords"]
        )
        if security_hits and best["category"] != "security":
            best = RULES[0]
            best_hits = security_hits

        labels = list(best["labels"]) + ["triage:auto"]
        return TriageResult(
            issue_number=issue.number,
            category=best["category"],
            labels=labels,
            priority=best["priority"],
            confidence=round(min(0.99, 0.6 + 0.1 * best_hits), 2),
        )

    def apply(self, issue: Issue, result: TriageResult) -> TriageResult:
        """把分类结果写回共享状态，模拟打标签动作。"""
        self.team.get("triage").log(
            "label",
            f"Issue #{issue.number} → {result.category}/{result.priority} "
            f"[{' '.join(result.labels)}]",
        )
        return result
