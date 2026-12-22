import json
from dataclasses import asdict
from typing import Any

from langchain_core.output_parsers import JsonOutputParser
from langchain_core.prompts import PromptTemplate

from shop_agent.domain.dialogue.state import DialogueState
from shop_agent.domain.knowledge.intents import KnowledgeIntent
from shop_agent.domain.plan.models import TurnPlan
from shop_agent.domain.task.flow.models import Flow, FlowsList
from shop_agent.infrastructure.llm import llm
from shop_agent.prompts.history_builder import HistoryBuilder
from shop_agent.prompts.loader import load_prompt


class TurnPlanner:
    """本轮意图规划器：调用 LLM 预测本轮对话计划（TurnPlan）。

    根据当前对话状态、可用流程（flows）和知识意图，决定本轮走
    任务 / 知识 / 闲聊哪条路径；规划结果需再经 TurnPlanValidator 校验，
    执行与状态维护由 DialogueEngine 负责。
    """

    async def predict(
        self,
        state: DialogueState,
        flows: FlowsList,
        knowledge_intents: dict[str, KnowledgeIntent],
    ) -> TurnPlan:
        """预测本轮计划。"""
        # 组装提示词输入，再交给 LLM 生成计划
        prompt_inputs = self._build_prompt_inputs(state, flows, knowledge_intents)
        return await self._predict_from_prompt_inputs(prompt_inputs)

    def _build_prompt_inputs(
        self,
        state: DialogueState,
        flows: FlowsList,
        knowledge_intents: dict[str, KnowledgeIntent],
    ) -> dict[str, Any]:
        """构造规划提示词所需的上下文输入。"""
        user_message = HistoryBuilder._render_user_message(
            state.pending_turn.user_message
        )
        history = HistoryBuilder.build(state.current_session().turns)
        active_task = state.active_task
        focused_object = state.focused_object
        _flows: list[Flow] = flows.flows
        return {
            "current_conversation": history,
            "user_message": user_message,
            # 可用流程列表（不包含步骤细节，避免提示词过长）
            "available_flows_json": json.dumps(
                {
                    "flows": [
                        {k: v for k, v in asdict(flow).items() if k != "steps"}
                        for flow in _flows
                    ]
                },
                ensure_ascii=False,
            ),
            # 当前执行中的用户任务
            "active_task_json": json.dumps(
                asdict(active_task) if active_task is not None else None,
                ensure_ascii=False,
            ),
            # 被挂起的任务，便于规划恢复
            "interrupted_tasks_json": json.dumps(
                [asdict(task) for task in state.paused_tasks],
                ensure_ascii=False,
            ),
            # 当前对话焦点对象（订单/商品）
            "focused_object_json": json.dumps(
                asdict(focused_object) if focused_object is not None else None,
                ensure_ascii=False,
            ),
            # 可选知识意图（id + 描述）
            "knowledge_intents_json": json.dumps(
                [
                    {"id": intent.id, "description": intent.description}
                    for intent in knowledge_intents.values()
                ],
                ensure_ascii=False,
            ),
        }

    async def _predict_from_prompt_inputs(
        self,
        prompt_inputs: dict[str, Any],
    ) -> TurnPlan:
        """加载提示词模板并调用 LLM，解析为 TurnPlan。"""
        prompt_text = load_prompt("turn_plan")
        prompt = PromptTemplate.from_template(
            prompt_text,
            template_format="jinja2",
        )

        # 提示词 -> LLM -> JSON 解析
        chain = prompt | llm | JsonOutputParser()
        llm_output = await chain.ainvoke(prompt_inputs)
        return TurnPlan.from_dict(llm_output)
