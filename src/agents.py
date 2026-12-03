"""Agent 角色与团队：注册、职责声明、事件记录。"""

from __future__ import annotations

from .state import TeamState

# 每个角色的固定职责，团队编成时展示给人工看
ROLE_DUTIES = {
    "reviewer": "审查代码规范与逻辑，产出逐行评论",
    "ci-watcher": "监听 CI 结果，检查测试覆盖情况",
    "triage": "Issue 自动分类、打标签、定优先级",
    "communicator": "汇总审查结论并升级通知人工",
}


class Agent:
    """一个具名 Agent，角色决定职责，技能决定能参与哪些检查。"""

    def __init__(self, role: str, name: str, skills: list[str], state: TeamState):
        if role not in ROLE_DUTIES:
            raise ValueError(f"未知角色: {role}")
        self.role = role
        self.name = name
        self.skills = skills
        self.duty = ROLE_DUTIES[role]
        self.state = state

    def log(self, action: str, detail: str) -> None:
        """所有动作写入共享事件流，便于事后审计。"""
        self.state.emit(self.name, action, detail)

    def __repr__(self) -> str:
        return f"<Agent {self.name} ({self.role})>"


class AgentTeam:
    """多 Agent 团队：集中注册、按角色取用、统一编成视图。"""

    def __init__(self, state: TeamState | None = None):
        self.state = state or TeamState()
        self.agents: dict[str, Agent] = {}
        self.register("reviewer", "Review-Bot", ["style", "logic"])
        self.register("ci-watcher", "CI-Sentinel", ["coverage", "ci-status"])
        self.register("triage", "Triage-Bot", ["classify", "label"])
        self.register("communicator", "Comms-Bot", ["notify", "escalate"])

    def register(self, role: str, name: str, skills: list[str] | None = None) -> Agent:
        """注册或替换一个角色的 Agent；角色必须在职责表内。"""
        agent = Agent(role, name, skills or [], self.state)
        self.agents[role] = agent
        agent.log("register", f"{name} 加入团队，职责：{agent.duty}")
        return agent

    def get(self, role: str) -> Agent:
        if role not in self.agents:
            raise KeyError(f"团队中没有角色: {role}")
        return self.agents[role]

    def has(self, role: str) -> bool:
        return role in self.agents

    def roster(self) -> list[dict[str, str]]:
        return [
            {
                "role": role,
                "name": agent.name,
                "duty": agent.duty,
                "skills": ", ".join(agent.skills),
            }
            for role, agent in self.agents.items()
        ]
