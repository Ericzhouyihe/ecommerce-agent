from shop_agent.domain.dialogue.state import DialogueState
from shop_agent.domain.knowledge.intents import KnowledgeIntent
from shop_agent.domain.plan.models import (
    ClarifyReason,
    TurnPlan,
    TurnPlanValidationResult,
)


class TurnPlanValidator:
    """本轮计划校验器：检查 TurnPlanner 产出的 TurnPlan 是否合法。

    校验规则：
    - 必须且只能命中 task / knowledge / chitchat 其中一条路径；
    - 任务路径必须包含可执行指令；
    - 知识路径必须包含意图，且需要对象的意图要求当前存在匹配的焦点对象。
    校验失败时返回澄清原因，由 DialogueEngine 转为追问。
    """

    def validate(
        self,
        turn_plan: TurnPlan,
        state: DialogueState,
        knowledge_intents: dict[str, KnowledgeIntent],
    ) -> TurnPlanValidationResult:
        """校验本轮计划，返回校验结果。"""
        active_tracks = self._active_tracks(turn_plan)
        # 没有任何路径命中，无法执行
        if not active_tracks:
            return self._reject(ClarifyReason.MISSING_TRACK)
        # 同时命中多条路径，需要用户澄清先处理哪一个
        if len(active_tracks) > 1:
            return self._reject(ClarifyReason.MULTIPLE_TRACKS)

        track = active_tracks[0]
        # 任务路径：校验是否包含任务指令
        if track == "task":
            return self._validate_task(turn_plan)
        # 知识路径：校验意图及所需焦点对象
        if track == "knowledge":
            return self._validate_knowledge(
                turn_plan, state=state, knowledge_intents=knowledge_intents
            )
        # 闲聊路径无需额外校验
        return TurnPlanValidationResult(valid=True)

    @staticmethod
    def _active_tracks(turn_plan: TurnPlan) -> list[str]:
        """返回计划中非空的路径列表。"""
        tracks: list[str] = []
        if turn_plan.task is not None:
            tracks.append("task")
        if turn_plan.knowledge is not None:
            tracks.append("knowledge")
        if turn_plan.chitchat is not None:
            tracks.append("chitchat")
        return tracks

    def _reject(
        self,
        reason: ClarifyReason,
    ) -> TurnPlanValidationResult:
        """构造校验失败结果。"""
        return TurnPlanValidationResult(
            valid=False,
            reason=reason,
        )

    def _validate_task(
        self,
        turn_plan: TurnPlan,
    ) -> TurnPlanValidationResult:
        """校验任务路径：必须包含至少一条任务指令。"""
        task_plan = turn_plan.task
        if task_plan is None or not task_plan.commands:
            return self._reject(ClarifyReason.MISSING_TASK_COMMANDS)
        # TODO: 更多的校验规则
        return TurnPlanValidationResult(valid=True)

    def _validate_knowledge(
        self,
        turn_plan: TurnPlan,
        state: DialogueState,
        knowledge_intents: dict[str, KnowledgeIntent],
    ) -> TurnPlanValidationResult:
        """校验知识路径：意图不能为空，且所需焦点对象必须存在。"""
        knowledge_plan = turn_plan.knowledge
        if knowledge_plan is None or not knowledge_plan.intents:
            return self._reject(ClarifyReason.MISSING_KNOWLEDGE_INTENT)

        focused_object = state.focused_object
        for intent in knowledge_plan.intents:
            intent_meta = knowledge_intents[intent]
            required_object = intent_meta.requires_object
            # 该意图需要特定类型的对象（如 order/product）
            if required_object is not None:
                # 当前没有焦点对象，或对象类型不匹配，提示用户先发送对象
                if focused_object is None or focused_object.type != required_object:
                    return self._reject(ClarifyReason.MISSING_FOCUSED_OBJECT)

        return TurnPlanValidationResult(valid=True)
