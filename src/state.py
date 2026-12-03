"""共享状态：多 Agent 之间的任务认领、事件流与审计。

所有写操作都加锁，避免并发审查时出现"两个 Agent 同时处理同一个 PR"的冲突。
"""

from __future__ import annotations

import threading
import time
from typing import Any

from .models import Notification, ReviewReport


class TeamState:
    """团队共享状态，线程安全。"""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.claims: dict[int, str] = {}
        self.events: list[dict[str, Any]] = []
        self.notifications: list[Notification] = []
        self.reports: dict[int, ReviewReport] = {}

    def claim(self, pr_number: int, agent: str) -> bool:
        """认领 PR；已被别人认领则返回 False，从而避免冲突。"""
        with self._lock:
            if pr_number in self.claims:
                return False
            self.claims[pr_number] = agent
            self.emit(agent, "claim", f"PR #{pr_number} 已认领")
            return True

    def release(self, pr_number: int, agent: str) -> None:
        with self._lock:
            if self.claims.get(pr_number) == agent:
                self.claims.pop(pr_number, None)
                self.emit(agent, "release", f"PR #{pr_number} 已释放")

    def emit(self, agent: str, action: str, detail: str) -> None:
        """追加一条带时间戳的事件。"""
        with self._lock:
            self.events.append(
                {
                    "ts": round(time.time(), 3),
                    "agent": agent,
                    "action": action,
                    "detail": detail,
                }
            )

    def notify(self, notification: Notification) -> None:
        with self._lock:
            self.notifications.append(notification)
            self.emit("communicator", "notify", notification.message)

    def save_report(self, report: ReviewReport) -> None:
        with self._lock:
            self.reports[report.pr_number] = report
            self.emit("reviewer", "report", f"PR #{report.pr_number} 报告已归档")

    def snapshot(self) -> dict[str, Any]:
        """给看板用的状态快照。"""
        with self._lock:
            return {
                "active_claims": dict(self.claims),
                "events": len(self.events),
                "notifications": len(self.notifications),
                "reports": len(self.reports),
                "high_risk_prs": [n for n, r in self.reports.items() if r.high_risk],
            }
