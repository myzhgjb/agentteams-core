"""agentteams-core 单元测试：注册、并行审查、评论、分诊、升级、状态同步。

运行：python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.agents import AgentTeam  # noqa: E402
from src.escalation import Escalation  # noqa: E402
from src.models import Issue, PRTask, Severity  # noqa: E402
from src.review import ReviewPipeline  # noqa: E402
from src.state import TeamState  # noqa: E402
from src.triage import IssueTriage  # noqa: E402


class TestAgentTeam(unittest.TestCase):
    def test_default_roster(self):
        team = AgentTeam()
        self.assertEqual(len(team.roster()), 4)
        for role in ("reviewer", "ci-watcher", "triage", "communicator"):
            self.assertTrue(team.has(role))
            self.assertEqual(team.get(role).role, role)

    def test_register_and_unknown_role(self):
        team = AgentTeam()
        agent = team.register("reviewer", "Senior-Reviewer", ["logic"])
        self.assertEqual(team.get("reviewer").name, "Senior-Reviewer")
        self.assertEqual(agent.skills, ["logic"])
        with self.assertRaises(ValueError):
            team.register("unknown", "X")

    def test_agent_log_writes_shared_state(self):
        state = TeamState()
        team = AgentTeam(state)
        team.get("reviewer").log("check", "测试事件")
        self.assertEqual(state.events[-1]["agent"], "Review-Bot")
        self.assertEqual(state.events[-1]["detail"], "测试事件")


class TestPRTask(unittest.TestCase):
    def test_flags(self):
        pr = PRTask(1, "标题", "alice", ["src/payment/webhook.py", "tests/test_a.py"])
        self.assertTrue(pr.touches_sensitive)
        self.assertTrue(pr.has_tests)
        plain = PRTask(2, "标题", "bob", ["README.md"])
        self.assertFalse(plain.touches_sensitive)


class TestReviewPipeline(unittest.TestCase):
    def setUp(self):
        self.state = TeamState()
        self.team = AgentTeam(self.state)
        self.pipeline = ReviewPipeline(self.team, self.state)

    def test_parallel_review_produces_comments(self):
        pr = PRTask(10, "新增接口", "alice", ["src/api/user.py", "tests/test_api.py"])
        report = self.pipeline.run(pr)
        self.assertEqual(report.pr_number, 10)
        self.assertEqual(len(report.comments), 4)
        self.assertTrue(all(c.line >= 0 for c in report.comments))
        self.assertGreater(report.duration_ms, 0)
        self.assertEqual(self.state.reports[10].verdict, report.verdict)

    def test_risk_score_and_block(self):
        pr = PRTask(11, "修复登录", "bob", ["src/auth/login.py"], ci_passed=False)
        report = self.pipeline.run(pr)
        self.assertTrue(report.high_risk)
        self.assertGreaterEqual(report.risk_score, 8)
        self.assertEqual(report.verdict, "block")
        self.assertTrue(any(c.severity == Severity.CRITICAL for c in report.comments))

    def test_claim_conflict(self):
        pr = PRTask(12, "重复任务", "carol", ["README.md"])
        self.assertTrue(self.state.claim(12, "Other-Agent"))
        with self.assertRaises(RuntimeError):
            self.pipeline.run(pr)

    def test_comment_format(self):
        pr = PRTask(13, "文档", "dave", ["README.md"])
        report = self.pipeline.run(pr)
        text = report.comments[0].format()
        self.assertIn("README.md:", text)
        self.assertIn("[info]", text)


class TestIssueTriage(unittest.TestCase):
    def setUp(self):
        self.state = TeamState()
        self.triage = IssueTriage(AgentTeam(self.state), self.state)

    def test_bug_classification(self):
        result = self.triage.classify(Issue(20, "登录接口报错", "高峰期出现错误"))
        self.assertEqual(result.category, "bug")
        self.assertEqual(result.priority, "P1")
        self.assertIn("bug", result.labels)

    def test_security_priority_override(self):
        result = self.triage.classify(Issue(21, "token 疑似泄露", "建议尽快修复"))
        self.assertEqual(result.category, "security")
        self.assertEqual(result.priority, "P0")

    def test_docs_classification(self):
        result = self.triage.classify(Issue(22, "补充 README 文档", "增加中文说明"))
        self.assertEqual(result.category, "docs")
        self.assertEqual(result.priority, "P3")

    def test_apply_adds_event(self):
        issue = Issue(23, "如何配置", "咨询")
        before = len(self.state.events)
        result = self.triage.apply(issue, self.triage.classify(issue))
        self.assertEqual(result.category, "question")
        self.assertGreater(len(self.state.events), before)


class TestEscalation(unittest.TestCase):
    def setUp(self):
        self.state = TeamState()
        self.team = AgentTeam(self.state)
        self.escalation = Escalation(self.team, self.state)
        self.pipeline = ReviewPipeline(self.team, self.state)

    def test_first_time_contributor_escalates(self):
        pr = PRTask(30, "补充文档", "newbie", ["README.md"],
                    first_time_contributor=True)
        report = self.pipeline.run(pr)
        should, reasons = self.escalation.should_escalate(pr, report)
        self.assertTrue(should)
        self.assertIn("首次贡献者", reasons)
        notice = self.escalation.escalate(pr, report, reasons)
        self.assertEqual(notice.level, "P1")
        self.assertEqual(len(self.state.notifications), 1)

    def test_no_escalation_for_regular_pr(self):
        pr = PRTask(31, "普通变更", "veteran", ["src/api/a.py"])
        report = self.pipeline.run(pr)
        should, reasons = self.escalation.should_escalate(pr, report)
        self.assertFalse(should)
        self.assertEqual(reasons, [])

    def test_snapshot(self):
        pr = PRTask(32, "高风险", "alice", ["src/token/store.py"])
        report = self.pipeline.run(pr)
        should, reasons = self.escalation.should_escalate(pr, report)
        self.escalation.escalate(pr, report, reasons)
        snap = self.state.snapshot()
        self.assertEqual(snap["reports"], 1)
        self.assertEqual(snap["notifications"], 1)
        self.assertIn(32, snap["high_risk_prs"])
        self.assertEqual(snap["active_claims"], {})


if __name__ == "__main__":
    unittest.main()
