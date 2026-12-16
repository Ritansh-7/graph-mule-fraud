from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from fraud_platform.api.main import app, session_dependency
from fraud_platform.database.models import Base


def test_score_is_idempotent_and_alert_review_is_audited(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'api.db'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override_session():
        with factory() as session:
            yield session

    app.dependency_overrides[session_dependency] = override_session
    try:
        client = TestClient(app)
        payload = {
            "transaction_id": "tx-1",
            "event_time": 2,
            "amount": 100,
            "source_account": "a",
            "dest_account": "b",
            "transaction_probability": 0.9,
        }
        headers = {"Idempotency-Key": "event-1"}
        first = client.post("/transactions/score", json=payload, headers=headers)
        assert first.status_code == 200
        assert first.json()["decision"] == "REVIEW"
        duplicate = client.post("/transactions/score", json=payload, headers=headers)
        assert duplicate.json()["idempotent_replay"] is True
        alerts = client.get("/alerts").json()
        assert len(alerts) == 1
        review = client.post(
            f"/alerts/{alerts[0]['id']}/review",
            json={"status": "IN_REVIEW", "analyst": "test", "note": "triage started"},
        )
        assert review.status_code == 200
        history = client.get(f"/alerts/{alerts[0]['id']}/history").json()
        assert history[0]["new_status"] == "IN_REVIEW"
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
