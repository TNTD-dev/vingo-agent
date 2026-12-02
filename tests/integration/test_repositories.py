import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from vingo_agent.persistence import repositories as repo

pytest_plugins = ["tests.integration.test_migration"]

pytestmark = pytest.mark.integration


@pytest.fixture
async def engine(database_url, monkeypatch):
    engine = create_async_engine(database_url)

    @asynccontextmanager
    async def transaction():
        async with engine.begin() as conn:
            yield conn

    monkeypatch.setattr(repo, "transaction", transaction)
    yield engine
    await engine.dispose()


async def test_repositories_serializeSeq_andCompareState(engine):
    c = await repo.create_conversation(uuid4(), "BUYER")
    command = uuid4()
    turn = await repo.create_turn(c["id"], command, "hash")
    assert (await repo.create_turn(c["id"], command, "hash"))["id"] == turn["id"]
    with pytest.raises(ValueError, match="COMMAND_CONFLICT"):
        await repo.create_turn(c["id"], command, "different")
    assert await repo.acquire_turn(c["id"], turn["id"], 150)
    assert not await repo.acquire_turn(c["id"], uuid4(), 150)
    await repo.release_turn(c["id"], uuid4())
    assert (await repo.get_conversation(c["id"]))["active_turn_id"] == turn["id"]
    await asyncio.gather(
        *(repo.append_messages(c["id"], turn["id"], [{"kind": "USER", "content": {"text": "x"}}]) for _ in range(5))
    )
    _, rows = await repo.load_context(c["id"])
    assert [r["seq"] for r in rows] == [1, 2, 3, 4, 5]
    assert await repo.transition_turn(turn["id"], "RUNNING", "COMPLETED")
    assert not await repo.transition_turn(turn["id"], "RUNNING", "FAILED")
    await repo.save_summary(c["id"], 2, "goals")
    await repo.save_summary(c["id"], 1, "stale")
    summary, rows = await repo.load_context(c["id"])
    assert summary["content"] == "goals"
    assert len(rows) == 3
    resource_id = uuid4()
    await repo.add_refs(c["id"], "EVENT", [resource_id, resource_id])
    assert await repo.has_ref(c["id"], "EVENT", resource_id)
    assert not await repo.has_ref(c["id"], "ORDER", resource_id)
    assert not await repo.has_ref(uuid4(), "EVENT", resource_id)
    async with engine.begin() as conn:
        action = (
            await conn.execute(
                text(
                    "INSERT INTO agent.pending_action (conversation_id, actor_id, role, operation, state, "
                    "payload, display, expires_at) VALUES (:c, uuidv7(), 'BUYER', 'HOLD_SEATS', "
                    "'PENDING', '{}', '{}', now()) RETURNING id"
                ),
                {"c": c["id"]},
            )
        ).scalar_one()
    assert not await repo.transition_action(action, "PENDING", 2, "CONFIRMED")
    results = await asyncio.gather(*(repo.transition_action(action, "PENDING", 1, "CONFIRMED") for _ in range(2)))
    assert sorted(results) == [False, True]


async def test_role_canOnlyAccessAgentSchema(engine):
    sql = Path("scripts/local_agent_role.sql").read_text()
    async with engine.begin() as conn:
        # DO chứa dấu chấm phẩy, gửi nguyên khối riêng.
        end = sql.index("END $$;") + len("END $$;")
        await conn.execute(text(sql[:end]))
        for statement in sql[end:].split(";"):
            if statement.strip():
                await conn.execute(text(statement))
        await conn.execute(text("CREATE TABLE IF NOT EXISTS public.business_secret (id int)"))
        await conn.execute(text("SET LOCAL ROLE vingo_agent"))
        await conn.execute(text("INSERT INTO agent.conversation (owner_id, role) VALUES (uuidv7(), 'BUYER')"))
    with pytest.raises(Exception, match="permission denied"):
        async with engine.begin() as conn:
            await conn.execute(text("SET LOCAL ROLE vingo_agent"))
            await conn.execute(text("SELECT * FROM public.business_secret"))


async def test_inputUsage_readsLatestSuccessfulMeasurement_fromSameConversation(engine):
    cid = (await repo.create_conversation(uuid4(), "BUYER"))["id"]
    assert await repo.get_last_input_usage(cid) is None
    for index, (state, tokens, chars) in enumerate(
        [
            ("COMPLETED", 20, 80),
            ("AWAITING_CONFIRMATION", 30, 150),
            ("FAILED", 100, 1000),
            ("COMPLETED", 0, 500),
            ("COMPLETED", None, None),
        ]
    ):
        turn = await repo.create_turn(cid, uuid4(), f"usage-{index}")
        await repo.set_input_usage(turn["id"], tokens, chars)
        await repo.transition_turn(turn["id"], "RUNNING", state)
    assert dict(await repo.get_last_input_usage(cid)) == {"last_input_tokens": 30, "last_input_chars": 150}
    assert await repo.get_last_input_usage(uuid4()) is None


async def test_refCodes_resolveOnlyWithinConversationAndType(engine):
    c = await repo.create_conversation(uuid4(), "BUYER")
    other = await repo.create_conversation(uuid4(), "BUYER")
    order, unseen = uuid4(), uuid4()
    await repo.add_refs(c["id"], "ORDER", [order])
    await repo.set_ref_codes(c["id"], "ORDER", {order: "EV0001", unseen: "EV0002"})
    assert await repo.find_ref_by_code(c["id"], "ORDER", "EV0001") == order
    # Mã chỉ gắn được vào Ref đã có: đơn chưa xuất hiện trong hội thoại không tra ra được.
    assert await repo.find_ref_by_code(c["id"], "ORDER", "EV0002") is None
    assert await repo.find_ref_by_code(other["id"], "ORDER", "EV0001") is None
    assert await repo.find_ref_by_code(c["id"], "TICKET", "EV0001") is None


async def test_latestTurnBlocks_scopesPricingAndRespectsFormSubmission(engine):
    cid = (await repo.create_conversation(uuid4(), "ADMIN"))["id"]
    other = (await repo.create_conversation(uuid4(), "ADMIN"))["id"]
    target = {"type": "EventPricingForm", "event_id": str(uuid4())}
    first = target | {"event_title": "Bản đầu"}
    latest = target | {"event_title": "Bản mới"}
    other_event = target | {"event_id": str(uuid4())}

    async def save(conversation_id, final):
        turn = await repo.create_turn(conversation_id, uuid4(), "hash")
        await repo.transition_turn(turn["id"], "RUNNING", "COMPLETED", final_text_and_blocks=final)

    await save(cid, {"blocks": [first]})
    await save(cid, {"blocks": [latest]})
    await save(cid, {"blocks": [other_event]})
    await save(cid, {"blocks": [], "text": "Trao đổi thêm"})
    await save(other, {"blocks": [target | {"event_title": "Hội thoại khác"}]})
    assert await repo.latest_turn_blocks(cid) == [other_event]
    assert await repo.latest_turn_blocks(cid, matching_block=target) == [latest]
    await save(cid, {"blocks": [], "submitted_form": "pricing"})
    assert await repo.latest_turn_blocks(cid) == []
