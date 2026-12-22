import asyncio
import json

from sqlalchemy import select
from sqlalchemy.dialects.mysql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from shop_agent.domain.dialogue.state import DialogueState
from shop_agent.infrastructure.db import database
from shop_agent.infrastructure.db.database import close_db_engine, init_db_engine
from shop_agent.infrastructure.db.models.dialogue_state import DialogueStateRecord


class DialogueStateRepository:
    """对话状态仓储：负责 DialogueState 在数据库中的读取和保存。

    数据库表 dialogue_state 以 sender_id 为主键，state_json 字段保存
    序列化后的完整对话状态。
    """

    def __init__(self, session: AsyncSession):
        self.session = session

    async def load_state(self, sender_id: str) -> DialogueState:
        """按 sender_id 加载对话状态，不存在则返回一个全新的空状态。"""
        sql = select(DialogueStateRecord).where(
            DialogueStateRecord.sender_id == sender_id
        )
        result = await self.session.execute(sql)
        state = result.scalar_one_or_none()
        if state:
            # 将数据库中的 state_json 反序列化为 DialogueState 对象
            dialogue_state: DialogueState = DialogueState.from_dict(
                json.loads(state.state_json)
            )
            return dialogue_state
        else:
            return DialogueState(sender_id=sender_id)

    async def save_state(self, state: DialogueState):
        """保存对话状态：按 sender_id 插入或更新（upsert）。"""
        # 将 state 序列化为 JSON 字符串
        state_json: str = json.dumps(state.to_dict())
        # 主键冲突时改为更新 state_json 字段
        insert_stmt = insert(DialogueStateRecord).values(
            sender_id=state.sender_id, state_json=state_json
        )
        upsert_stmt = insert_stmt.on_duplicate_key_update(
            state_json=insert_stmt.inserted.state_json
        )

        await self.session.execute(upsert_stmt)
        await self.session.commit()


if __name__ == "__main__":
    # 手动测试：初始化数据库连接，读取并打印指定用户的状态
    init_db_engine()

    async def test():
        async with database.session_factory() as session:
            repo = DialogueStateRepository(session)

            # state = DialogueState(
            #     sender_id="test_sender",
            #     active_task=TaskContext(
            #         flow_id="flow-1", step_id="step-1", slots={"order_id": "order-1"}
            #     ),
            # )
            # await repo.save_state(state)

            loaded_state = await repo.load_state("test_sender")
            print(loaded_state)
        await close_db_engine()

    asyncio.run(test())
