"""审查流水线：三个 Agent 并行检查同一 PR，产出逐行评论与风险结论。"""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from .agents import AgentTeam
from .models import (
    PRTask,
    ReviewComment,
    ReviewReport,
    SEVERITY_WEIGHT,
    Severity,
)
from .state import TeamState


class ReviewPipeline:
    """并行审查流水线。

    三条检查线互不依赖，用线程池并发执行：
    reviewer（规范） / ci-watcher（覆盖与 CI） / 安全扫描（敏感路径）。
    """

    def __init__(self, team: AgentTeam, state: TeamState | None = None):
        self.team = team
        self.state = state or team.state

    def _style_check(self, pr: PRTask) -> list[ReviewComment]:
        """代码规范检查：按路径启发式发现可维护性问题。"""
        reviewer = self.team.get("reviewer")
        comments: list[ReviewComment] = []
        for path in pr.files:
            low = path.lower()
            if "api" in low or "view" in low:
                comments.append(
                    ReviewComment(reviewer.name, path, 42, Severity.WARNING,
                                  "路由函数偏长，建议拆分为服务层调用")
                )
            elif "util" in low:
                comments.append(
                    ReviewComment(reviewer.name, path, 8, Severity.INFO,
                                  "工具函数命名规范，符合团队约定")
                )
            else:
                comments.append(
                    ReviewComment(reviewer.name, path, 15, Severity.INFO,
                                  "未发现明显规范问题")
                )
        reviewer.log("style_check", f"PR #{pr.number} 规范检查完成：{len(comments)} 条评论")
        return comments

    def _coverage_check(self, pr: PRTask) -> list[ReviewComment]:
        """CI / 测试覆盖检查：缺测试或 CI 失败都要拦截。"""
        watcher = self.team.get("ci-watcher")
        comments: list[ReviewComment] = []
        if not pr.has_tests:
            comments.append(
                ReviewComment(watcher.name, pr.files[0] if pr.files else "/", 1,
                              Severity.WARNING, "未发现配套测试文件，请补充单元测试")
            )
        if not pr.ci_passed:
            comments.append(
                ReviewComment(watcher.name, "CI", 0, Severity.CRITICAL,
                              "CI 流水线失败，禁止合并")
            )
        if not comments:
            comments.append(
                ReviewComment(watcher.name, "tests/", 1, Severity.INFO,
                              "CI 通过且测试文件齐备")
            )
        watcher.log("coverage_check", f"PR #{pr.number} 覆盖检查完成")
        return comments

    def _security_check(self, pr: PRTask) -> list[ReviewComment]:
        """安全扫描：认证、令牌、支付等敏感区变更列为高风险。"""
        scanner = self.team.get("reviewer")  # reviewer 兼任静态安全扫描
        comments: list[ReviewComment] = []
        if pr.touches_sensitive:
            for path in pr.files:
                if any(k in path.lower() for k in ("auth", "token", "payment", "secret", "credential")):
                    comments.append(
                        ReviewComment(scanner.name, path, 23, Severity.CRITICAL,
                                      "敏感路径变更，需人工复核密钥与鉴权逻辑")
                    )
        else:
            comments.append(
                ReviewComment(scanner.name, "SECURITY", 0, Severity.INFO,
                              "未命中敏感路径规则")
            )
        scanner.log("security_scan", f"PR #{pr.number} 安全扫描完成")
        return comments

    def checkers(self) -> list[Callable[[PRTask], list[ReviewComment]]]:
        """返回三条并行检查线，便于测试单独调用。"""
        return [self._style_check, self._coverage_check, self._security_check]

    def run(self, pr: PRTask) -> ReviewReport:
        """执行审查；同一 PR 被别的 Agent 认领时拒绝重复处理。"""
        if not self.state.claim(pr.number, self.team.get("reviewer").name):
            raise RuntimeError(f"PR #{pr.number} 已被其他 Agent 认领")
        started = time.perf_counter()
        comments: list[ReviewComment] = []
        try:
            with ThreadPoolExecutor(max_workers=3) as pool:
                futures = [pool.submit(check, pr) for check in self.checkers()]
                for future in futures:
                    comments.extend(future.result())
            score = sum(SEVERITY_WEIGHT[c.severity] for c in comments)
            if any(c.severity == Severity.CRITICAL for c in comments):
                verdict = "block"
            elif any(c.severity == Severity.WARNING for c in comments):
                verdict = "changes_requested"
            else:
                verdict = "approve"
            report = ReviewReport(
                pr_number=pr.number,
                comments=comments,
                risk_score=score,
                verdict=verdict,
                duration_ms=(time.perf_counter() - started) * 1000,
            )
            self.state.save_report(report)
            return report
        finally:
            self.state.release(pr.number, self.team.get("reviewer").name)
