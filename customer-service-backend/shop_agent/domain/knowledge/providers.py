import asyncio
import json
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from shop_agent.conf.config import settings
from shop_agent.domain.dialogue.state import DialogueState, FocusedObject
from shop_agent.infrastructure import http_client


@dataclass
class KnowledgeChunk:
    """知识片段：检索到的一段文本内容，供回复生成器拼接到提示词中。"""

    content: str


class KnowledgeProvider(ABC):
    """知识提供者抽象基类：每种来源实现自己的 retrieve 检索逻辑。"""

    provider_id = ""  # 提供者唯一标识，注册表中按此 ID 查找

    @abstractmethod
    async def retrieve(
            self,
            state: DialogueState,
    ) -> list[KnowledgeChunk]:
        """根据当前对话状态检索并返回知识片段列表。"""
        pass


class ProductAPIProvider(KnowledgeProvider):
    """商品知识提供者：根据焦点商品 ID 调用电商接口获取商品详情。"""

    provider_id = 'api.product'

    async def retrieve(self, state: DialogueState) -> list[KnowledgeChunk]:
        """读取当前焦点商品信息并格式化为知识片段。"""
        product_id = state.focused_object.id
        data: dict[str, Any] = await self._get_product_info_by_id(product_id)
        # 将商品数据序列化为易读的 JSON 文本
        text = json.dumps(data, ensure_ascii=False, indent=2)
        return [KnowledgeChunk(content=f"商品信息:\n{text}")]

    async def _get_product_info_by_id(self, product_id: str) -> dict[str, Any]:
        """请求电商接口，按商品 ID 获取商品详情数据。"""
        url = f"{settings.commerce_api_base_url}/products/{product_id}"
        response = await http_client.http_client.get(url)
        return response.json()["data"]


class OrderAPIProvider(KnowledgeProvider):
    """订单知识提供者：根据焦点订单号并发的获取订单与物流信息。"""

    provider_id = 'api.order'

    async def retrieve(self, state: DialogueState) -> list[KnowledgeChunk]:
        """并发拉取订单与物流信息，合并为一条知识片段返回。"""
        focused_object = state.focused_object
        order_number = focused_object.id

        # 并发请求订单详情和物流信息，减少等待时间
        order_payload, logistics_payload = await asyncio.gather(
            self._fetch_order(order_number),
            self._fetch_logistics(order_number),
        )

        return [
            KnowledgeChunk(
                content="订单与物流信息：\n"
                        + json.dumps(
                    {
                        "order_number": order_number,
                        "order": order_payload,
                        "logistics": logistics_payload,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
        ]

    async def _fetch_order(self, order_number) -> dict[str, Any]:
        """请求电商接口，按订单号获取订单详情。"""
        url = f"{settings.commerce_api_base_url}/orders/{order_number}"
        response = await http_client.http_client.get(url)
        return response.json()["data"]

    async def _fetch_logistics(self, order_number) -> dict[str, Any]:
        """请求电商接口，按订单号获取物流信息；无数据时返回空字典。"""
        url = f"{settings.commerce_api_base_url}/orders/{order_number}/logistics"
        response = await http_client.http_client.get(url)
        return response.json().get("data", {})


class FAQProvider(KnowledgeProvider):
    """FAQ 知识提供者：当前为占位实现，固定返回未检索到问题的提示。"""

    provider_id = 'faq.default'

    async def retrieve(self, state: DialogueState) -> list[KnowledgeChunk]:
        """返回默认 FAQ 占位知识片段。"""
        return [KnowledgeChunk(content="未检索到相关问题")]


class RAGProvider(KnowledgeProvider):
    """RAG 知识提供者：当前为占位实现，固定返回未检索到信息的提示。"""

    provider_id = 'rag.default'

    async def retrieve(self, state: DialogueState) -> list[KnowledgeChunk]:
        """返回默认 RAG 占位知识片段。"""
        return [KnowledgeChunk(content="未检索到相关信息")]


if __name__ == '__main__':
    # 本地调试：以示例订单状态调用订单提供者并打印检索结果
    provider = OrderAPIProvider()
    state = DialogueState(sender_id="u1", focused_object=FocusedObject(id="A20260410001", type="order"))
    http_client.init_http_client()


    async def test():
        chunks = await provider.retrieve(state)
        print(chunks[0].content)

        await http_client.close_http_client()


    asyncio.run(test())
