import hashlib
import json

import joblib
import numpy as np
import pandas as pd
from fastapi.testclient import TestClient
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from fraud_platform.api import main as api_main
from fraud_platform.api.main import app, session_dependency
from fraud_platform.common.config import get_settings
from fraud_platform.database.models import Base, ModelVersion, PredictionAuditLog
from fraud_platform.models.serving import ModelBundle


def _bundle(tmp_path):
    artifact = tmp_path / "model.joblib"
    frame = pd.DataFrame({"feature_a": [0.0, 0.1, 0.9, 1.0]})
    model = LogisticRegression().fit(frame, [0, 0, 1, 1])
    joblib.dump(model, artifact)
    metadata = {
        "model_name": "unit_test",
        "model_version": "test-v1",
        "feature_columns": ["feature_a"],
        "threshold": 0.5,
        "sha256": hashlib.sha256(artifact.read_bytes()).hexdigest(),
    }
    artifact.with_suffix(".json").write_text(json.dumps(metadata), encoding="utf-8")
    return ModelBundle.load(artifact)


def test_model_bundle_checks_hash_and_feature_contract(tmp_path):
    bundle = _bundle(tmp_path)
    assert 0 <= bundle.predict_probability({"feature_a": 0.9}) <= 1
    with np.testing.assert_raises_regex(ValueError, "feature keys mismatch"):
        bundle.predict_probability({"feature_b": 0.9})
    bundle.artifact_path.write_bytes(b"corrupted")
    with np.testing.assert_raises_regex(ValueError, "SHA-256"):
        ModelBundle.load(bundle.artifact_path)


def test_ieee_cis_bundle_builds_training_compatible_mixed_feature_row(tmp_path):
    artifact = tmp_path / "ieee-model.joblib"
    columns = ["amount", "log_amount", "event_time", "ProductCD", "card1"]
    pipeline = Pipeline(
        [
            (
                "features",
                ColumnTransformer(
                    [
                        (
                            "categorical",
                            OneHotEncoder(handle_unknown="ignore"),
                            ["ProductCD", "card1"],
                        ),
                        ("numeric", "passthrough", ["amount", "log_amount", "event_time"]),
                    ]
                ),
            ),
            ("classifier", LogisticRegression()),
        ]
    )
    sample = pd.DataFrame(
        {
            "amount": [10.0, 20.0, 100.0, 200.0],
            "log_amount": np.log1p([10.0, 20.0, 100.0, 200.0]),
            "event_time": [1.0, 2.0, 3.0, 4.0],
            "ProductCD": ["W", "W", "C", "C"],
            "card1": ["1", "1", "2", "2"],
        }
    )
    pipeline.fit(sample[columns], [0, 0, 1, 1])
    joblib.dump(pipeline, artifact)
    metadata = {
        "model_name": "ieee_test",
        "model_version": "ieee-test-v1",
        "dataset": "ieee-cis",
        "feature_columns": columns,
        "categorical_fields": ["ProductCD", "card1"],
        "input_transform": "ieee_cis_transaction",
        "threshold": 0.5,
        "sha256": hashlib.sha256(artifact.read_bytes()).hexdigest(),
    }
    artifact.with_suffix(".json").write_text(json.dumps(metadata), encoding="utf-8")
    bundle = ModelBundle.load(artifact)
    probability = bundle.predict_probability(
        {"amount": 25.0, "event_time": 8.0, "ProductCD": "W", "card1": None}
    )
    assert 0 <= probability <= 1
    with np.testing.assert_raises_regex(ValueError, "unexpected IEEE-CIS"):
        bundle.predict_probability(
            {"amount": 25.0, "event_time": 8.0, "ProductCD": "W", "unknown": "x"}
        )

    engine = create_engine(f"sqlite:///{tmp_path / 'ieee-predict.db'}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override_session():
        with factory() as session:
            yield session

    app.dependency_overrides[session_dependency] = override_session
    try:
        with TestClient(app) as client:
            app.state.model_bundle = bundle
            response = client.post(
                "/predict",
                json={
                    "transaction_id": "ieee-card-1",
                    "event_time": 8,
                    "amount": 25,
                    "tx_type": "W",
                    "features": {"card1": "1"},
                },
            )
            assert response.status_code == 200, response.text
            assert response.json()["model_version"] == "ieee-test-v1"
    finally:
        app.dependency_overrides.clear()
        app.state.model_bundle = None
        engine.dispose()


def test_api_loads_model_bundle_once_during_startup(tmp_path, monkeypatch):
    _bundle(tmp_path)
    artifact = tmp_path / "model.joblib"
    monkeypatch.setenv("FRAUD_MODEL_PATH", str(artifact))
    monkeypatch.setenv("FRAUD_MODEL_THRESHOLD", "0.75")
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            info = client.get("/model-info").json()
            assert info["model_version"] == "test-v1"
            assert info["threshold"] == 0.75
    finally:
        app.state.model_bundle = None
        monkeypatch.delenv("FRAUD_MODEL_PATH", raising=False)
        monkeypatch.delenv("FRAUD_MODEL_THRESHOLD", raising=False)
        get_settings.cache_clear()


def test_predict_and_batch_persist_scored_transactions(tmp_path):
    db_engine = create_engine(f"sqlite:///{tmp_path / 'predict.db'}")
    Base.metadata.create_all(db_engine)
    factory = sessionmaker(bind=db_engine, expire_on_commit=False)

    def override_session():
        with factory() as session:
            yield session

    app.dependency_overrides[session_dependency] = override_session
    try:
        with TestClient(app) as client:
            app.state.model_bundle = _bundle(tmp_path)
            body = {
                "transaction_id": "card-1",
                "event_time": 10,
                "amount": 25,
                "features": {"feature_a": 0.95},
            }
            response = client.post("/predict", json=body, headers={"Idempotency-Key": "evt-1"})
            assert response.status_code == 200, response.text
            result = response.json()
            assert result["prediction"] == "fraud"
            assert result["model_version"] == "test-v1"
            assert result["request_id"] == response.headers["x-request-id"]
            assert result["fraud_probability"] > result["threshold"]

            replay = client.post("/predict", json=body, headers={"Idempotency-Key": "evt-1"})
            assert replay.json()["idempotent_replay"] is True
            batch_body = {
                "transactions": [
                    {**body, "transaction_id": "card-2"},
                    {**body, "transaction_id": "card-3", "features": {"feature_a": 0.05}},
                ]
            }
            batch = client.post("/predict/batch", json=batch_body)
            assert batch.status_code == 200, batch.text
            assert len(batch.json()["results"]) == 2
            invalid_batch = client.post(
                "/predict/batch",
                json={
                    "transactions": [
                        {**body, "transaction_id": "card-4"},
                        {**body, "transaction_id": "card-5", "features": {"wrong": 0.1}},
                    ]
                },
            )
            assert invalid_batch.status_code == 422
            assert client.get("/model-info").json()["loaded"] is True
            assert len(client.get("/transactions").json()) == 3
            with factory() as session:
                assert session.query(ModelVersion).count() == 1
                assert session.query(PredictionAuditLog).count() == 4
    finally:
        app.dependency_overrides.clear()
        app.state.model_bundle = None
        db_engine.dispose()


def test_new_alert_schedules_one_email_and_replay_does_not_resend(tmp_path, monkeypatch):
    db_engine = create_engine(f"sqlite:///{tmp_path / 'email-alert.db'}")
    Base.metadata.create_all(db_engine)
    factory = sessionmaker(bind=db_engine, expire_on_commit=False)
    sent = []

    def override_session():
        with factory() as session:
            yield session

    monkeypatch.setattr(api_main, "is_email_configured", lambda settings=None: True)
    monkeypatch.setattr(api_main, "send_fraud_alert_email", lambda **kwargs: sent.append(kwargs))
    app.dependency_overrides[session_dependency] = override_session
    body = {
        "transaction_id": "email-alert-tx",
        "event_time": 1,
        "amount": 25,
        "transaction_probability": 1.0,
        "simulated": True,
    }
    try:
        with TestClient(app) as client:
            status = client.get("/notifications/status")
            assert status.status_code == 200
            assert status.json()["provider"] == "gmail"
            assert status.json()["configured"] is True
            first = client.post("/transactions/score", json=body)
            assert first.status_code == 200
            assert sent[0]["transaction_id"] == "email-alert-tx"
            replay = client.post("/transactions/score", json=body)
            assert replay.status_code == 200
            assert replay.json()["idempotent_replay"] is True
            assert len(sent) == 1
    finally:
        app.dependency_overrides.clear()
        db_engine.dispose()
