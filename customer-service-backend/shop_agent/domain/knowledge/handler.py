from shop_agent.domain.dialogue.messages import BotMessage
from shop_agent.domain.dialogue.state import DialogueState
from shop_agent.domain.knowledge.intents import KnowledgeIntent
from shop_agent.domain.knowledge.providers import KnowledgeChunk
from shop_agent.domain.knowledge.registry import KnowledgeProviderRegistry
from shop_agent.domain.knowledge.responder import KnowledgeResponder


class KnowledgeHandler:
    """知识问答处理器：根据知识意图检索知识片段并生成回复。"""

    def __init__(self, knowledge_intents: dict[str, KnowledgeIntent],
                 provider_registry: KnowledgeProviderRegistry,
                 knowledge_responder: KnowledgeResponder):
        self.knowledge_intents = knowledge_intents
        self.provider_registry = provider_registry
        self.knowledge_responder = knowledge_responder

    async def handle(self, intents: list[str], state: DialogueState) -> list[BotMessage]:
        """处理知识问答：按意图找知识来源 -> 检索知识 -> 生成回复。"""
        # 根据意图寻找知识来源
        provider_ids: list[str] = self._get_provider_ids_by_intents(intents)

        # 获取知识：遍历各知识来源，合并检索到的知识片段
        chunks: list[KnowledgeChunk] = []
        for provider_id in provider_ids:
            provider = self.provider_registry.get(provider_id)
            current_chunks = await provider.retrieve(state)
            # 将当前来源的知识片段展开追加到结果列表
            chunks.extend(current_chunks)

        # 生成响应
        return await self.knowledge_responder.respond(
            user_message=state.pending_turn.user_message,
            recent_turns=state.current_session().turns,
            chunks=chunks
        )

    def _get_provider_ids_by_intents(self, intents: list[str]) -> list[str]:
        """根据意图 ID 列表收集并去重对应的知识来源（provider）ID。"""
        provider_ids: list[str] = []
        for intent in intents:
            # 展开合并该意图关联的所有 provider_id
            provider_ids.extend(self.knowledge_intents[intent].provider_ids)
        # 去重，避免重复检索同一来源
        return list(set(provider_ids))
