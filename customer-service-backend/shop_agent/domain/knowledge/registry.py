from shop_agent.domain.knowledge.providers import (
    KnowledgeProvider,
    ProductAPIProvider,
    OrderAPIProvider,
    RAGProvider,
    FAQProvider,
)


class KnowledgeProviderRegistry:
    """知识提供者注册表：按 provider_id 管理并查找所有知识来源。"""

    def __init__(self, providers: list[KnowledgeProvider]) -> None:
        """初始化注册表，将提供者列表按 provider_id 建立索引。"""
        self._providers_by_id = {p.provider_id: p for p in providers}

    def get(self, provider_id: str) -> KnowledgeProvider:
        """根据 provider_id 获取对应的知识提供者实例。"""
        return self._providers_by_id[provider_id]


if __name__ == "__main__":
    registry = KnowledgeProviderRegistry(
        [ProductAPIProvider(), OrderAPIProvider(), RAGProvider(), FAQProvider()]
    )
