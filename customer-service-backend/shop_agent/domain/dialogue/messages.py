from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class MessageType(Enum):
    """用户消息类型。"""

    TEXT = "text"  # 文本消息
    OBJECT = "object"  # 对象消息（如订单/商品卡片）


@dataclass
class MessageObject:
    """消息中携带的对象数据（如订单、商品卡片）。"""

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
    def from_dict(cls, data: dict[str, Any]) -> "MessageObject":
        return cls(
            type=data["type"],
            id=data["id"],
            title=data["title"],
            attributes=data["attributes"],
        )


@dataclass
class UserMessage:
    """用户发送的一条消息：文本消息或对象消息二选一。"""

    sender_id: str  # 发送者 ID
    message_id: str  # 消息 ID
    type: MessageType  # 消息类型
    text: str | None = None  # 文本内容（TEXT 类型时使用）
    object: MessageObject | None = None  # 对象内容（OBJECT 类型时使用）

    def to_dict(self) -> dict[str, Any]:
        return {
            "sender_id": self.sender_id,
            "message_id": self.message_id,
            "type": self.type.value,
            "text": self.text,
            "object": self.object.to_dict() if self.object else None,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "UserMessage":
        return cls(
            sender_id=data["sender_id"],
            message_id=data["message_id"],
            type=MessageType(data["type"]),
            text=data["text"],
            object=MessageObject.from_dict(data["object"]) if data["object"] else None,
        )


@dataclass
class BotMessage:
    """机器人回复的一条消息：文本或对象二选一。"""

    text: str | None = None  # 回复文本
    object: MessageObject | None = None  # 回复附带的卡片对象

    def to_dict(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "object": self.object.to_dict() if self.object else None,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BotMessage":
        return cls(
            text=data["text"],
            object=MessageObject.from_dict(data["object"]) if data["object"] else None,
        )


@dataclass
class ProcessResult:
    """DialogueEngine 处理一条用户消息后的返回结果。"""

    sender_id: str  # 发送者 ID
    message_id: str  # 对应的用户消息 ID
    messages: list[BotMessage]  # 本轮机器人回复列表
