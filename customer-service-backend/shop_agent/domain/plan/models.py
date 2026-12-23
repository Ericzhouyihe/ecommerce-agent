from dataclasses import dataclass, field
from enum import Enum

from shop_agent.domain.task.command.commands import Command


@dataclass
class TaskTurnPlan:
    """任务路径计划：本轮要执行的任务指令列表。"""

    commands: list[Command] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "TaskTurnPlan":
        return cls(
            commands=[Command.from_dict(command) for command in data["commands"]]
        )


@dataclass
class KnowledgeTurnPlan:
    """知识路径计划：本轮要回答的知识意图 ID 列表。"""

    intents: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> "KnowledgeTurnPlan":
        return cls(intents=data["intents"])


@dataclass
class ChitchatTurnPlan:
    """闲聊路径计划：无额外参数，存在即表示走闲聊。"""

    pass


@dataclass(slots=True)
class TurnPlan:
    """本轮对话计划：task / knowledge / chitchat 三条路径至多命中一条。"""

    task: TaskTurnPlan | None = None  # 任务路径
    knowledge: KnowledgeTurnPlan | None = None  # 知识路径
    chitchat: ChitchatTurnPlan | None = None  # 闲聊路径

    @classmethod
    def from_dict(cls, data: dict) -> "TurnPlan":
        """从 LLM 输出的字典解析为本轮计划。"""
        return cls(
            task=TaskTurnPlan.from_dict(data["task"])
            if data.get("task") is not None
            else None,
            knowledge=KnowledgeTurnPlan.from_dict(data["knowledge"])
            if data.get("knowledge") is not None
            else None,
            chitchat=ChitchatTurnPlan() if data.get("chitchat") is not None else None,
        )


class ClarifyReason(str, Enum):
    """需要澄清追问的原因。"""

    MISSING_TRACK = "missing_track"  # 未命中任何路径
    MULTIPLE_TRACKS = "multiple_tracks"  # 同时命中多条路径
    MISSING_TASK_COMMANDS = "missing_task_commands"  # 任务路径缺少指令
    MISSING_KNOWLEDGE_INTENT = "missing_knowledge_intent"  # 知识路径缺少意图
    MISSING_FOCUSED_OBJECT = "missing_focused_object"  # 缺少所需的焦点对象
    OBJECT_REQUIRES_INTENT = "object_requires_intent"  # 收到对象但未说明要办理的业务


@dataclass
class TurnPlanValidationResult:
    """本轮计划校验结果：valid 为 False 时携带澄清原因。"""

    valid: bool
    reason: ClarifyReason | None = None
