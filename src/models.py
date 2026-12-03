"""数据模型：PR 任务、审查评论与报告、Issue、分类结果、通知。"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Severity(str, Enum):
    """评论严重级别，权重用于计算风险分。"""

    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


SEVERITY_WEIGHT = {
    Severity.INFO: 0,
    Severity.WARNING: 2,
    Severity.CRITICAL: 4,
}

# 命中这些关键词的文件被视为敏感区，安全扫描重点关注
SENSITIVE_KEYWORDS = ("auth", "token", "payment", "secret", "credential")


@dataclass
class PRTask:
    """一个待审查的 PR 元数据。"""

    number: int
    title: str
    author: str
    files: list[str]
    first_time_contributor: bool = False
    ci_passed: bool = True

    @property
    def touches_sensitive(self) -> bool:
        """是否触碰认证/支付等敏感区。"""
        return any(
            any(k in path.lower() for k in SENSITIVE_KEYWORDS) for path in self.files
        )

    @property
    def has_tests(self) -> bool:
        return any("test" in path.lower() for path in self.files)


@dataclass
class ReviewComment:
    """一条逐行审查评论。"""

    agent: str
    path: str
    line: int
    severity: Severity
    message: str

    def format(self) -> str:
        return f"{self.path}:{self.line} [{self.severity.value}] {self.message} ({self.agent})"


@dataclass
class ReviewReport:
    """一次 PR 审查的汇总报告。"""

    pr_number: int
    comments: list[ReviewComment] = field(default_factory=list)
    risk_score: int = 0
    verdict: str = "approve"
    duration_ms: float = 0.0

    @property
    def high_risk(self) -> bool:
        return any(c.severity == Severity.CRITICAL for c in self.comments)


@dataclass
class Issue:
    """一个待分类的 Issue。"""

    number: int
    title: str
    body: str
    author: str = "community"


@dataclass
class TriageResult:
    """Issue 自动分类结果。"""

    issue_number: int
    category: str
    labels: list[str]
    priority: str
    confidence: float


@dataclass
class Notification:
    """发给人工/频道的结构化通知。"""

    channel: str
    target: str
    level: str
    message: str
