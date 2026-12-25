import asyncio

from sma.events import EventBus


async def test_publish_then_subscribe_replays(conn):
    bus = EventBus(conn)
    bus.publish("a", {"n": 1})
    bus.publish("b", {"n": 2})
    it = bus.subscribe(0)
    got = [await anext(it), await anext(it)]
    assert [e.type for e in got] == ["a", "b"]
    assert got[0].id < got[1].id


async def test_replay_since_id(conn):
    bus = EventBus(conn)
    e1 = bus.publish("a", {})
    bus.publish("b", {})
    it = bus.subscribe(e1.id)
    assert (await anext(it)).type == "b"


async def test_live_delivery(conn):
    bus = EventBus(conn)
    it = bus.subscribe(0)
    task = asyncio.create_task(anext(it))
    await asyncio.sleep(0)
    bus.publish("live", {"x": 1})
    e = await asyncio.wait_for(task, 1)
    assert e.type == "live" and e.payload == {"x": 1}
