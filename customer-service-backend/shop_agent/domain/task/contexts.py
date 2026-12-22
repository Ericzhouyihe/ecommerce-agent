from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class TaskContext:
    """用户任务的执行上下文。

    记录当前正在执行的 flow、所在步骤以及已收集的槽位，
    用于中断、挂起和恢复任务时保存进度。
    """

    flow_id: str
    step_id: str | None = None
    slots: dict = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"flow_id": self.flow_id, "step_id": self.step_id, "slots": self.slots}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TaskContext":
        return cls(
            flow_id=data["flow_id"], step_id=data["step_id"], slots=data["slots"]
        )


@dataclass
class SystemContext:
    """系统任务上下文的基类。

    系统任务由任务事件触发（如开始、中断、取消、恢复或收集信息），
    优先级高于用户任务。子类根据 flow_id 区分具体事件类型。
    """

    flow_id: str
    step_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SystemContext":
        # 根据 flow_id 反序列化为对应的系统任务上下文子类
        clz = FLOW_ID_TO_CONTEXT_CLASS[data["flow_id"]]
        return clz(**data)


@dataclass
class StartedSystemContext(SystemContext):
    """系统任务启动事件：记录被启动的 flow。"""

    started_flow_id: str = ""
    started_flow_name: str = ""


@dataclass
class InterruptedSystemContext(SystemContext):
    """系统任务中断事件：记录被打断的 flow 以及随后启动的 flow。"""

    interrupted_flow_id: str = ""
    interrupted_flow_name: str = ""
    started_flow_id: str = ""
    started_flow_name: str = ""


@dataclass
class CanceledSystemContext(SystemContext):
    """系统任务取消事件：记录被取消的 flow。"""

    canceled_flow_id: str = ""
    canceled_flow_name: str = ""


@dataclass
class ResumedSystemContext(SystemContext):
    """系统任务恢复事件：记录被恢复的 flow。"""

    resumed_flow_id: str = ""
    resumed_flow_name: str = ""


@dataclass
class CollectSystemContext(SystemContext):
    """系统收集信息事件：记录当前要收集的槽位名及已收集的响应。"""

    slot_name: str = ""
    response: dict[str, Any] = field(default_factory=dict)


# flow_id 到系统任务上下文类的映射，用于反序列化
FLOW_ID_TO_CONTEXT_CLASS = {
    "system_task_started": StartedSystemContext,
    "system_task_interrupted": InterruptedSystemContext,
    "system_task_canceled": CanceledSystemContext,
    "system_task_resumed": ResumedSystemContext,
    "system_collect_information": CollectSystemContext,
}
