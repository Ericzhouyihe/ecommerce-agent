import time

from shop_agent.domain.chitchat.handler import ChitchatHandler
from shop_agent.domain.clarify.responder import ClarifyResponder
from shop_agent.domain.dialogue.messages import (
    BotMessage,
    MessageType,
    ProcessResult,
    UserMessage,
)
from shop_agent.domain.dialogue.state import DialogueState, FocusedObject
from shop_agent.domain.knowledge.handler import KnowledgeHandler
from shop_agent.domain.plan.models import ClarifyReason
from shop_agent.domain.plan.turn_planner import TurnPlanner
from shop_agent.domain.plan.validator import TurnPlanValidator
from shop_agent.domain.task.command.commands import Command, SetSlotsCommand
from shop_agent.domain.task.contexts import CollectSystemContext
from shop_agent.domain.task.flow.models import FlowsList
from shop_agent.domain.task.flow.steps import CollectSlotStep
from shop_agent.domain.task.handler import TaskHandler


class DialogueEngine:
    """对话引擎：处理单条用户消息的总入口。

    负责会话准备、轮次（Turn）生命周期管理，并根据消息类型分发：
    - 文本消息：交由 TurnPlanner 规划本轮意图，TurnPlanValidator 校验后，
      路由到任务 / 知识 / 闲聊处理器；
    - 对象消息：根据当前正在收集的槽位生成 set_slots 指令并执行任务。

    注意：意图规划本身由 TurnPlanner 完成，本类负责编排流程、维护状态并汇总回复。
    """

    def __init__(
        self,
        turn_planner: TurnPlanner,
        task_handler: TaskHandler,
        knowledge_handler: KnowledgeHandler,
        chitchat_handler: ChitchatHandler,
        clarify_responder: ClarifyResponder,
        turn_plan_validator: TurnPlanValidator,
    ) -> None:
        self.turn_planner = turn_planner
        self.task_handler = task_handler
        self.knowledge_handler = knowledge_handler
        self.chitchat_handler = chitchat_handler
        self.clarify_responder = clarify_responder
        self.turn_plan_validator = turn_plan_validator

    async def process_message(
        self, state: DialogueState, user_message: UserMessage
    ) -> ProcessResult:
        """处理一条消息，直接修改 state，返回本轮结果。"""
        # 准备会话：无会话/超时则新建会话
        self._prepare_session(state)
        # 开启本轮记录（写入 pending_turn）
        self._begin_turn(state, user_message)

        if user_message.type is MessageType.TEXT:
            # 文本消息：进入规划 - 校验 - 路由链路
            messages = await self._handle_text_message(state=state)
        else:
            # 对象消息：先记住焦点对象，再按槽位填充处理
            state.set_focused_object(
                FocusedObject.from_dict(user_message.object.to_dict())
            )
            messages = await self._handle_object_message(
                message=user_message, state=state
            )

        # 将本轮机器人回复写入并提交到当前会话历史
        state.pending_turn.bot_messages.extend(messages)
        state.commit_pending_turn()

        return ProcessResult(
            sender_id=user_message.sender_id,
            message_id=user_message.message_id,
            messages=messages,
        )

    def _prepare_session(self, state: DialogueState) -> None:
        session = state.current_session()
        now = time.time()
        if session is None:
            state.start_session()
            return
        # 距离上次活跃超过1小时, 再收到新消息, 关闭当前会话, 重置状态
        if now - session.last_activity_at > 60 * 60:
            state.close_current_session()
            state.reset_runtime_state_for_new_session()
            state.start_session()
        else:
            session.last_activity_at = now

    @staticmethod
    def _begin_turn(state: DialogueState, message: UserMessage) -> None:
        state.begin_turn(message)

    async def _handle_text_message(
        self,
        state: DialogueState,
    ) -> list[BotMessage]:
        # 预测本轮计划（任务 / 知识 / 闲聊）
        turn_plan = await self.turn_planner.predict(
            state, self.task_handler.flows, self.knowledge_handler.knowledge_intents
        )
        # 校验计划是否合法，不合法则转为澄清追问
        validation = self.turn_plan_validator.validate(
            turn_plan,
            state=state,
            knowledge_intents=self.knowledge_handler.knowledge_intents,
        )
        if not validation.valid:
            return await self.clarify_responder.respond(
                state=state, reason=validation.reason
            )

        # 任务分支：直接执行任务指令
        if turn_plan.task is not None:
            return await self.task_handler.handle(
                commands=turn_plan.task.commands,
                state=state,
            )
        # 知识分支：先挂起当前用户任务，再回答知识问题
        elif turn_plan.knowledge is not None:
            if state.active_task:
                state.interrupt_active_task()
            return await self.knowledge_handler.handle(
                state=state,
                intents=turn_plan.knowledge.intents,
            )

        # 兜底为闲聊：同样先挂起当前用户任务
        if state.active_task:
            state.interrupt_active_task()
        return await self.chitchat_handler.handle(state=state)

    async def _handle_object_message(
        self,
        message: UserMessage,
        state: DialogueState,
    ) -> list[BotMessage]:
        """处理对象消息（用户发送的订单/商品卡片）。

        若对象类型与当前正在收集的槽位匹配，生成 set_slots 指令并执行任务；
        否则返回澄清追问，引导用户说明想办理的业务。
        """
        command = self._object_slot_command(
            message=message,
            state=state,
            flows=self.task_handler.flows,
        )
        # 对象无法匹配当前收集的槽位，提示用户补充意图
        if command is None:
            return await self.clarify_responder.respond(
                state=state,
                reason=ClarifyReason.OBJECT_REQUIRES_INTENT,
            )

        # 生成槽位填充指令，交给任务处理器执行
        return await self.task_handler.handle(commands=[command], state=state)

    def _object_slot_command(
        self,
        message: UserMessage,
        state: DialogueState,
        flows: FlowsList,
    ) -> Command | None:
        """将对象消息映射为槽位填充指令。

        仅当对象类型与当前正在收集的槽位匹配时返回 set_slots 指令：
        - order 卡片 -> order_number 槽位
        - product 卡片 -> product_id 槽位
        其余情况返回 None，由调用方转澄清追问。
        """
        message_object = message.object
        # 统一对象类型格式，避免大小写或首尾空格导致匹配失败
        object_type = message_object.type.strip().lower()
        collect_slot_name = self._current_collect_slot_name(state=state, flows=flows)

        # 订单卡片填充 order_number 槽位
        if object_type == "order" and collect_slot_name == "order_number":
            return SetSlotsCommand(
                command="set_slots",
                slots={"order_number": message_object.id},
            )
        # 商品卡片填充 product_id 槽位
        if object_type == "product" and collect_slot_name == "product_id":
            return SetSlotsCommand(
                command="set_slots",
                slots={"product_id": message_object.id},
            )

        return None

    @staticmethod
    def _current_collect_slot_name(
        state: DialogueState,
        flows: FlowsList,
    ) -> str | None:
        """返回当前正在收集的槽位名，没有则返回 None。

        优先级与 current_task 一致：系统任务优先于用户任务。
        """
        # 系统任务（如系统收集槽位）优先
        if isinstance(state.active_system_task, CollectSystemContext):
            return state.active_system_task.slot_name or None

        # 其次看当前用户任务所在的步骤是否为收集槽位步骤
        active_task = state.active_task
        if active_task is None:
            return None
        current_flow = flows.get_flow_by_id(active_task.flow_id)
        current_step = current_flow.get_step_by_id(active_task.step_id)
        if not isinstance(current_step, CollectSlotStep):
            return None
        return current_step.slot_name
