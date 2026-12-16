import asyncio

from fraud_platform.streaming.processor import LocalEventProcessor, replay


def test_replay_deduplicates_and_scores_before_graph_update():
    async def run():
        order = []

        async def scorer(event):
            order.append(("score", event["event_id"]))
            return {"risk": 0.2}

        async def update(event):
            order.append(("update", event["event_id"]))

        events = [
            {
                "event_id": "a",
                "event_time": 1,
                "amount": 1,
                "source_account": "x",
                "dest_account": "y",
            }
        ]
        state = await replay(events * 2, LocalEventProcessor(scorer, update))
        assert len(state.processed) == 1
        assert order == [("score", "a"), ("update", "a")]

    asyncio.run(run())
