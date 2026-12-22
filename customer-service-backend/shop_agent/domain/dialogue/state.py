import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from shop_agent.domain.dialogue.messages import BotMessage, UserMessage
from shop_agent.domain.task.contexts import SystemContext, TaskContext


@dataclass
class FocusedObject:
    """当前对话焦点对象（如用户发送的订单、商品卡片）。

    用户发送对象类型消息时，由 DialogueEngine 从 MessageObject 转换并写入
    DialogueState.focused_object，用于后续规划和澄清追问时提供上下文；
    开启新会话时会重置。
    """

    type: str  # 对象类型，如 order / product
    id: str  # 对象 ID
    title: str | None = None  # 展示名称
    attributes: dict = field(default_factory=dict)  # 额外属性

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.type,
            "id": self.id,
            "title": self.title,
            "attributes": self.attributes,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FocusedObject":
        return cls(
            type=data["type"],
            id=data["id"],
            title=data["title"],
            attributes=data["attributes"],
        )


@dataclass
class Turn:
    """一轮对话：用户的一条消息以及机器人对此的全部回复。"""

    turn_id: str
    user_message: UserMessage
    bot_messages: list[BotMessage]

    def to_dict(self) -> dict[str, Any]:
        return {
            "turn_id": self.turn_id,
            "user_message": self.user_message.to_dict(),
            "bot_messages": [msg.to_dict() for msg in self.bot_messages],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Turn":
        return cls(
            turn_id=data["turn_id"],
            user_message=UserMessage.from_dict(data["user_message"]),
            bot_messages=[BotMessage.from_dict(msg) for msg in data["bot_messages"]],
        )


@dataclass
class Session:
    """一次会话：记录开始/最后活跃/关闭时间以及包含的所有轮次。"""

    session_id: str
    started_at: float
    last_activity_at: float
    closed_at: float | None = None
    turns: list[Turn] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "started_at": self.started_at,
            "last_activity_at": self.last_activity_at,
            "closed_at": self.closed_at,
            "turns": [turn.to_dict() for turn in self.turns],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Session":
        return cls(
            session_id=data["session_id"],
            started_at=data["started_at"],
            last_activity_at=data["last_activity_at"],
            closed_at=data["closed_at"],
            turns=[Turn.from_dict(turn) for turn in data["turns"]],
        )


@dataclass
class DialogueState:
    """单个用户的对话运行时状态。

    包含任务上下文、当前焦点对象、会话历史以及当前进行中的轮次，
    由 DialogueEngine 在每轮消息处理时读写。
    """

    sender_id: str
    active_task: TaskContext | None = None  # 当前执行中的用户任务
    paused_tasks: list[TaskContext] = field(default_factory=list)  # 被中断挂起的用户任务
    active_system_task: SystemContext | None = None  # 当前系统任务，优先级高于用户任务
    focused_object: FocusedObject | None = None  # 当前对话焦点对象
    sessions: list[Session] = field(default_factory=list)  # 历史会话
    current_session_id: str | None = None  # 指向 sessions 中的当前会话
    pending_turn: Turn | None = None  # 当前轮次，commit 后写入当前会话

    def to_dict(self) -> dict[str, Any]:
        return {
            "sender_id": self.sender_id,
            "active_task": self.active_task.to_dict() if self.active_task else None,
            "paused_tasks": [task.to_dict() for task in self.paused_tasks],
            "active_system_task": self.active_system_task.to_dict()
            if self.active_system_task
            else None,
            "focused_object": self.focused_object.to_dict()
            if self.focused_object
            else None,
            "sessions": [session.to_dict() for session in self.sessions],
            "current_session_id": self.current_session_id,
            "pending_turn": self.pending_turn.to_dict() if self.pending_turn else None,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "DialogueState":
        return cls(
            sender_id=data["sender_id"],
            active_task=TaskContext.from_dict(data["active_task"])
            if data["active_task"]
            else None,
            paused_tasks=[TaskContext.from_dict(task) for task in data["paused_tasks"]],
            active_system_task=SystemContext.from_dict(data["active_system_task"])
            if data["active_system_task"]
            else None,
            focused_object=FocusedObject.from_dict(data["focused_object"])
            if data["focused_object"]
            else None,
            sessions=[Session.from_dict(session) for session in data["sessions"]],
            current_session_id=data["current_session_id"],
            pending_turn=Turn.from_dict(data["pending_turn"])
            if data["pending_turn"]
            else None,
        )

    def start_system_task(self, system_context: SystemContext):
        """启动系统任务"""
        self.active_system_task = system_context

    def end_system_task(self):
        """结束当前系统任务"""
        self.active_system_task = None

    def interrupt_active_task(self):
        """中断当前用户任务，将其挂起到 paused_tasks"""
        self.paused_tasks.append(self.active_task)
        self.active_task = None

    def start_task(self, task_context: TaskContext):
        """启动用户任务"""
        self.active_task = task_context

    def set_slots(self, slots: dict[str, Any]):
        """用 set_slots command 中的 slots 更新当前任务的槽位"""
        self.active_task.slots.update(slots)

    def cancel_active_task(self):
        """取消当前任务（同时清空用户任务和系统任务）"""
        self.active_task = None
        self.active_system_task = None

    def resume_task(self, flow_id: str):
        """按 flow_id 从挂起任务中恢复对应的用户任务"""
        for task in self.paused_tasks:
            if task.flow_id == flow_id:
                self.active_task = task
                self.paused_tasks.remove(task)
                break

    def current_session(self) -> Session | None:
        """返回当前会话，不存在则返回 None"""
        for session in self.sessions:
            if session.session_id == self.current_session_id:
                return session
        return None

    def current_task(self):
        """返回当前生效的任务，系统任务优先于用户任务"""
        return self.active_system_task or self.active_task

    def remove_slot(self, slot_name: str):
        """移除当前任务的指定槽位"""
        self.active_task.slots.pop(slot_name)

    def end_active_task(self):
        """结束当前用户任务"""
        self.active_task = None

    def start_session(self):
        """创建新会话并将其设为当前会话"""
        now = time.time()
        session = Session(
            session_id=str(uuid.uuid4()), started_at=now, last_activity_at=now
        )
        self.sessions.append(session)
        self.current_session_id = session.session_id

    def close_current_session(self):
        """关闭当前会话并清空当前会话 ID"""
        self.current_session().closed_at = time.time()
        self.current_session_id = None

    def reset_runtime_state_for_new_session(self):
        """会话超时新建时，重置上一会话遗留的运行时状态"""
        self.active_task = None
        self.active_system_task = None
        self.focused_object = None
        self.paused_tasks = []

    def begin_turn(self, message: UserMessage):
        """开启新一轮对话，写入 pending_turn"""
        self.pending_turn = Turn(
            turn_id=str(uuid.uuid4()), user_message=message, bot_messages=[]
        )

    def commit_pending_turn(self):
        """将当前轮次提交到当前会话历史并清空 pending_turn"""
        self.current_session().turns.append(self.pending_turn)
        self.pending_turn = None

    def set_focused_object(self, object: FocusedObject):
        """设置当前对话焦点对象"""
        self.focused_object = object
