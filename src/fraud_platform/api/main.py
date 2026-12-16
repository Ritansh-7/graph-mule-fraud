"""Local REST API. It accepts model probability from a caller and performs risk fusion."""

from __future__ import annotations

import json
import logging
import time
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from fraud_platform.api.metrics import (
    ALERTS_CREATED,
    AVAILABLE,
    CONTENT_TYPE_LATEST,
    PREDICTION_LATENCY,
    PREDICTION_REQUESTS,
    SCORE_REQUESTS,
    generate_latest,
)
from fraud_platform.api.schemas import (
    AlertResponse,
    AlertStatusRequest,
    PredictionBatchRequest,
    PredictionBatchResponse,
    PredictionRequest,
    PredictionResponse,
    ScoreRequest,
    ScoreResponse,
)
from fraud_platform.common.config import get_settings
from fraud_platform.database.models import (
    Alert,
    AlertReview,
    IdempotencyKey,
    ModelVersion,
    PredictionAuditLog,
    TransactionScore,
)
from fraud_platform.database.session import get_session_factory
from fraud_platform.models.serving import ModelBundle
from fraud_platform.notifications.email import is_email_configured, send_fraud_alert_email
from fraud_platform.risk.hybrid import HybridRiskEngine

logger = logging.getLogger("fraud_platform.api")


@asynccontextmanager
async def lifespan(application: FastAPI):
    settings = get_settings()
    try:
        application.state.model_bundle = (
            ModelBundle.load(settings.model_path, threshold_override=settings.model_threshold)
            if settings.model_path
            else None
        )
        if application.state.model_bundle:
            logger.info(f"Model bundle loaded: {application.state.model_bundle.model_version}")
        else:
            logger.info("No model bundle configured - /predict endpoints will return 503")
    except (FileNotFoundError, ValueError) as exc:
        logger.warning(f"Failed to load model bundle: {exc}. Continuing without model.")
        application.state.model_bundle = None
    yield


app = FastAPI(title="Graph Fraud Intelligence API", version="0.1.0", lifespan=lifespan)


@app.middleware("http")
async def request_context(request, call_next):
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
    request.state.request_id = request_id
    start = time.perf_counter()
    response = await call_next(request)
    elapsed = time.perf_counter() - start
    route = request.scope.get("route")
    response.headers["X-Request-ID"] = request_id
    if PREDICTION_LATENCY is not None:
        PREDICTION_LATENCY.labels(request.method, str(response.status_code)).observe(elapsed)
    logger.info(
        "api_request",
        extra={
            "request_id": request_id,
            "method": request.method,
            "route": getattr(route, "path", "unmatched"),
            "status_code": response.status_code,
            "latency_ms": round(elapsed * 1000, 3),
        },
    )
    return response


def session_dependency():
    factory = get_session_factory()
    with factory() as session:
        yield session


SessionDep = Depends(session_dependency)


def engine() -> HybridRiskEngine:
    settings = get_settings()
    bundle = getattr(app.state, "model_bundle", None)
    scorer = HybridRiskEngine(
        settings.risk_review_threshold,
        settings.risk_hold_threshold,
        graph_weight=settings.risk_graph_weight,
        model_version=bundle.model_version if bundle else "development",
    )
    calibrator_path = settings.artifact_dir / "calibration" / "hybrid_isotonic.joblib"
    if calibrator_path.exists():
        import joblib

        scorer.set_calibrator(joblib.load(calibrator_path))
        scorer.model_version = (
            f"{bundle.model_version}-calibrated" if bundle else "development-calibrated"
        )
    return scorer


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready(session: Session = SessionDep) -> dict[str, str]:
    try:
        session.execute(select(TransactionScore.transaction_id).limit(1))
    except Exception as exc:
        raise HTTPException(status_code=503, detail="database unavailable") from exc
    return {"status": "ready"}


@app.get("/models/version")
def model_version() -> dict[str, str]:
    return {"model_version": engine().model_version, "scorer": "weighted_hybrid_policy"}


@app.get("/model-info")
def model_info() -> dict:
    bundle = getattr(app.state, "model_bundle", None)
    if bundle is None:
        return {"loaded": False, "model_version": "development", "model_name": None}
    return {
        "loaded": True,
        "model_version": bundle.model_version,
        "model_name": bundle.metadata.get("model_name"),
        "dataset": bundle.metadata.get("dataset"),
        "threshold": bundle.threshold,
        "feature_count": len(bundle.metadata["feature_columns"]),
        "artifact_sha256": bundle.metadata["sha256"],
    }


@app.get("/notifications/status")
def notification_status() -> dict[str, str | bool | None]:
    settings = get_settings()
    return {
        "provider": "gmail",
        "configured": is_email_configured(settings),
        "recipient": settings.alert_email_to,
    }


def _predict_one(
    payload: PredictionRequest,
    *,
    session: Session,
    request_id: str,
    background_tasks: BackgroundTasks,
    idempotency_key: str | None = None,
) -> PredictionResponse:
    bundle = getattr(app.state, "model_bundle", None)
    if bundle is None:
        raise HTTPException(status_code=503, detail="no approved model artifact is configured")
    started = time.perf_counter()
    model_features = dict(payload.features)
    if bundle.metadata.get("input_transform") == "ulb_credit_card":
        if float(payload.features.get("Amount", float("nan"))) != payload.amount:
            raise HTTPException(status_code=422, detail="Amount must match features.Amount")
        if float(payload.features.get("Time", float("nan"))) != payload.event_time:
            raise HTTPException(status_code=422, detail="event_time must match features.Time")
    elif bundle.metadata.get("input_transform") == "ieee_cis_transaction":
        supplied_product = model_features.pop("ProductCD", payload.tx_type)
        if str(supplied_product) != payload.tx_type:
            raise HTTPException(status_code=422, detail="tx_type must match features.ProductCD")
        model_features.update(
            {
                "ProductCD": payload.tx_type,
                "amount": payload.amount,
                "event_time": payload.event_time,
            }
        )
    try:
        probability = bundle.predict_probability(model_features)
    except (TypeError, ValueError) as exc:
        if PREDICTION_REQUESTS is not None:
            PREDICTION_REQUESTS.labels("invalid_input").inc()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    score_request = ScoreRequest(
        transaction_id=payload.transaction_id,
        event_time=payload.event_time,
        amount=payload.amount,
        source_account=payload.source_account,
        dest_account=payload.dest_account,
        tx_type=payload.tx_type,
        transaction_probability=probability,
        simulated=payload.simulated,
    )
    score = score_transaction(
        score_request,
        background_tasks=background_tasks,
        session=session,
        idempotency_key=idempotency_key,
    )
    if score.idempotent_replay:
        persisted = session.get(TransactionScore, score.transaction_id)
        if persisted and persisted.fraud_probability is not None:
            probability = persisted.fraud_probability
    if PREDICTION_REQUESTS is not None:
        PREDICTION_REQUESTS.labels("success").inc()
    latency_ms = round((time.perf_counter() - started) * 1000, 3)
    if session.get(ModelVersion, bundle.model_version) is None:
        session.add(
            ModelVersion(
                version=bundle.model_version,
                model_name=str(bundle.metadata.get("model_name", "unknown")),
                dataset=str(bundle.metadata.get("dataset", "unknown")),
                artifact_sha256=str(bundle.metadata["sha256"]),
                threshold=bundle.threshold,
                validation_metrics=bundle.metadata.get("validation_metrics", {}),
                status="LOCAL_SERVING",
            )
        )
    prediction = "fraud" if probability >= bundle.threshold else "legitimate"
    session.add(
        PredictionAuditLog(
            transaction_id=score.transaction_id,
            request_id=request_id,
            model_version=bundle.model_version,
            fraud_probability=probability,
            threshold=bundle.threshold,
            prediction=prediction,
            decision=score.decision,
            latency_ms=latency_ms,
        )
    )
    session.commit()
    return PredictionResponse(
        transaction_id=score.transaction_id,
        fraud_probability=probability,
        prediction=prediction,
        risk_level=score.risk_category,
        model_version=bundle.model_version,
        threshold=bundle.threshold,
        prediction_timestamp=datetime.now(UTC),
        decision=score.decision,
        request_id=request_id,
        latency_ms=latency_ms,
        idempotent_replay=score.idempotent_replay,
    )


@app.post("/predict", response_model=PredictionResponse)
def predict(
    payload: PredictionRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    session: Session = SessionDep,
) -> PredictionResponse:
    return _predict_one(
        payload,
        session=session,
        request_id=request.state.request_id,
        background_tasks=background_tasks,
        idempotency_key=idempotency_key,
    )


@app.post("/predict/batch", response_model=PredictionBatchResponse)
def predict_batch(
    payload: PredictionBatchRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    session: Session = SessionDep,
) -> PredictionBatchResponse:
    bundle = getattr(app.state, "model_bundle", None)
    if bundle is None:
        raise HTTPException(status_code=503, detail="no approved model artifact is configured")
    # Validate the full batch before persisting any row, avoiding partial writes
    # caused by a malformed feature vector later in the batch.
    try:
        for item in payload.transactions:
            features = dict(item.features)
            if bundle.metadata.get("input_transform") == "ieee_cis_transaction":
                supplied_product = features.pop("ProductCD", item.tx_type)
                if str(supplied_product) != item.tx_type:
                    raise ValueError("tx_type must match features.ProductCD")
                features.update(
                    {
                        "ProductCD": item.tx_type,
                        "amount": item.amount,
                        "event_time": item.event_time,
                    }
                )
            bundle.predict_probability(features)
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    batch_request_id = request.state.request_id
    return PredictionBatchResponse(
        results=[
            _predict_one(
                item,
                session=session,
                request_id=batch_request_id,
                background_tasks=background_tasks,
            )
            for item in payload.transactions
        ]
    )


@app.get("/metrics", include_in_schema=False)
def metrics() -> Response:
    if not AVAILABLE:
        raise HTTPException(
            status_code=503, detail="install the monitoring extra to enable metrics"
        )
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/transactions/score", response_model=ScoreResponse)
def score_transaction(
    payload: ScoreRequest,
    background_tasks: BackgroundTasks,
    session: Session = SessionDep,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> ScoreResponse:
    existing = session.get(TransactionScore, payload.transaction_id)
    if idempotency_key:
        prior_key = session.scalar(
            select(IdempotencyKey).where(IdempotencyKey.key == idempotency_key)
        )
        if prior_key:
            existing = session.get(TransactionScore, prior_key.transaction_id)
    if existing:
        if SCORE_REQUESTS is not None:
            SCORE_REQUESTS.labels(existing.decision).inc()
        return ScoreResponse(
            transaction_id=existing.transaction_id,
            risk_score=existing.risk_score,
            risk_category=existing.risk_category,
            decision=existing.decision,
            reason_codes=existing.reason_codes,
            model_version=existing.model_version,
            idempotent_replay=True,
        )
    assessment = engine().score(
        payload.transaction_probability,
        source_account_risk=payload.source_account_risk,
        destination_account_risk=payload.destination_account_risk,
        community_risk=payload.community_risk,
        simulated=payload.simulated,
        reason_codes=payload.reason_codes,
    )
    record = TransactionScore(
        transaction_id=payload.transaction_id,
        event_time=payload.event_time,
        amount=payload.amount,
        fraud_probability=payload.transaction_probability,
        source_account=payload.source_account,
        dest_account=payload.dest_account,
        tx_type=payload.tx_type,
        risk_score=assessment.risk_score,
        risk_category=assessment.risk_category,
        decision=assessment.decision,
        reason_codes=assessment.reason_codes,
        model_version=assessment.model_version,
    )
    session.add(record)
    alert_created = assessment.decision in {"REVIEW", "SIMULATED_HOLD"}
    if alert_created:
        session.add(Alert(transaction_id=payload.transaction_id))
    if idempotency_key:
        session.add(IdempotencyKey(key=idempotency_key, transaction_id=payload.transaction_id))
    try:
        session.commit()
    except Exception as exc:
        session.rollback()
        # Concurrent duplicate deliveries are treated as an idempotent replay.
        existing = session.get(TransactionScore, payload.transaction_id)
        if existing:
            if SCORE_REQUESTS is not None:
                SCORE_REQUESTS.labels(existing.decision).inc()
            return ScoreResponse(
                transaction_id=existing.transaction_id,
                risk_score=existing.risk_score,
                risk_category=existing.risk_category,
                decision=existing.decision,
                reason_codes=existing.reason_codes,
                model_version=existing.model_version,
                idempotent_replay=True,
            )
        raise HTTPException(status_code=409, detail="idempotency conflict") from exc
    if SCORE_REQUESTS is not None:
        SCORE_REQUESTS.labels(assessment.decision).inc()
    if alert_created and ALERTS_CREATED is not None:
        ALERTS_CREATED.inc()
    if alert_created and is_email_configured():
        background_tasks.add_task(
            send_fraud_alert_email,
            transaction_id=payload.transaction_id,
            risk_score=assessment.risk_score,
            decision=assessment.decision,
            model_version=assessment.model_version,
            reason_codes=assessment.reason_codes,
        )
    return ScoreResponse(transaction_id=payload.transaction_id, **assessment.to_dict())


@app.get("/transactions")
def list_transactions(limit: int = 100, session: Session = SessionDep) -> list[dict]:
    limit = min(max(limit, 1), 1000)
    records = session.scalars(
        select(TransactionScore).order_by(TransactionScore.created_at.desc()).limit(limit)
    )
    return [
        {
            "transaction_id": r.transaction_id,
            "event_time": r.event_time,
            "amount": r.amount,
            "fraud_probability": r.fraud_probability,
            "source_account": r.source_account,
            "dest_account": r.dest_account,
            "risk_score": r.risk_score,
            "risk_category": r.risk_category,
            "decision": r.decision,
            "model_version": r.model_version,
            "created_at": r.created_at,
            "reason_codes": r.reason_codes,
        }
        for r in records
    ]


@app.get("/accounts")
def list_accounts(
    limit: int = 100,
    offset: int = 0,
    search: str = "",
    dataset: str = "paysim",
    session: Session = SessionDep,
) -> dict:
    limit = min(max(limit, 1), 1000)

    # Try to load from graph files first
    try:
        import pandas as pd

        base = get_settings().data_dir / "processed" / dataset / "graph" / "snapshots"
        snapshots = (
            sorted((p for p in base.iterdir() if p.is_dir()), key=lambda p: float(p.name))
            if base.exists()
            else []
        )
        if snapshots:
            folder = snapshots[-1]

            # Check file sizes before loading
            risk_path = folder / "account_risk.parquet"
            risk_size_mb = risk_path.stat().st_size / (1024 * 1024) if risk_path.exists() else 0

            # For large files, use chunked reading
            if risk_size_mb > 20:
                # Chunked approach: read in chunks, filter/sort progressively
                chunk_size = 10000
                all_data = []
                total_count = 0

                # First pass: count total and collect top risk accounts
                for chunk in pd.read_parquet(
                    risk_path,
                    columns=["account_id", "account_risk", "cutoff"],
                    chunksize=chunk_size,
                ):
                    if search:
                        chunk = chunk[chunk.account_id.str.contains(search, case=False, na=False)]
                    total_count += len(chunk)
                    all_data.append(chunk)
                    if total_count > 50000:  # Cap at 50k for search
                        break

                if all_data:
                    merged = pd.concat(all_data, ignore_index=True)
                else:
                    merged = pd.DataFrame(columns=["account_id", "account_risk", "cutoff"])
            else:
                # Small file - load directly
                account_risk = pd.read_parquet(
                    risk_path, columns=["account_id", "account_risk", "cutoff"]
                )

                # Apply search filter
                if search:
                    account_risk = account_risk[
                        account_risk.account_id.str.contains(search, case=False, na=False)
                    ]

                merged = account_risk.copy()
                total_count = len(merged)

            # Sort by risk score
            merged = merged.sort_values("account_risk", ascending=False)

            # Now load only the accounts we need for the current page + a bit more for merges
            paginated_ids = merged.iloc[offset : offset + limit]["account_id"].tolist()
            needed_ids = set(paginated_ids)

            # Load other data only for needed accounts
            communities = pd.read_parquet(
                folder / "communities.parquet", columns=["account_id", "community_id", "cutoff"]
            )
            communities = communities[communities.account_id.isin(needed_ids)]

            account_features = pd.read_parquet(
                folder / "account_features.parquet",
                columns=[
                    "account_id",
                    "cutoff",
                    "in_degree",
                    "out_degree",
                    "fan_in",
                    "fan_out",
                    "pagerank",
                ],
            )
            account_features = account_features[account_features.account_id.isin(needed_ids)]

            # Merge only the paginated rows
            paginated = merged.iloc[offset : offset + limit]
            paginated = paginated.merge(communities, on=["account_id", "cutoff"], how="left")
            paginated = paginated.merge(account_features, on=["account_id", "cutoff"], how="left")

            return {
                "accounts": [
                    {
                        "account_id": str(row.account_id),
                        "account_risk": float(row.account_risk),
                        "risk_category": "HIGH"
                        if row.account_risk >= 0.8
                        else "MEDIUM"
                        if row.account_risk >= 0.5
                        else "LOW",
                        "community_id": str(row.community_id)
                        if pd.notna(row.community_id)
                        else None,
                        "in_degree": int(row.in_degree) if pd.notna(row.in_degree) else 0,
                        "out_degree": int(row.out_degree) if pd.notna(row.out_degree) else 0,
                        "fan_in": int(row.fan_in) if pd.notna(row.fan_in) else 0,
                        "fan_out": int(row.fan_out) if pd.notna(row.fan_out) else 0,
                        "pagerank": float(row.pagerank) if pd.notna(row.pagerank) else 0.0,
                    }
                    for _, row in paginated.iterrows()
                ],
                "total": total_count,
                "limit": limit,
                "offset": offset,
                "source": "graph_files",
            }
    except Exception as exc:
        logger.warning(f"Failed to load accounts from graph files: {exc}")

    # Fallback to database
    records = session.scalars(select(TransactionScore).order_by(TransactionScore.created_at.desc()))
    result: dict[str, float] = {}
    for record in records:
        for account in (record.source_account, record.dest_account):
            if account:
                result[account] = max(result.get(account, 0.0), record.risk_score)

    accounts = [
        {"account_id": account_id, "max_risk_score": score}
        for account_id, score in sorted(result.items(), key=lambda item: item[1], reverse=True)
    ]

    # Apply search filter
    if search:
        accounts = [a for a in accounts if search.lower() in a["account_id"].lower()]

    total = len(accounts)
    paginated = accounts[offset : offset + limit]

    return {
        "accounts": paginated,
        "total": total,
        "limit": limit,
        "offset": offset,
        "source": "database",
    }


@app.get("/accounts/{account_id}")
def account_profile(
    account_id: str, session: Session = SessionDep, dataset: str = "paysim"
) -> dict:
    # Try to get from database first
    records = session.scalars(
        select(TransactionScore).where(
            (TransactionScore.source_account == account_id)
            | (TransactionScore.dest_account == account_id)
        )
    )
    rows = list(records)

    # If no database records, try to load from graph files
    if not rows:
        try:
            import pandas as pd

            base = get_settings().data_dir / "processed" / dataset / "graph" / "snapshots"
            snapshots = (
                sorted((p for p in base.iterdir() if p.is_dir()), key=lambda p: float(p.name))
                if base.exists()
                else []
            )
            if snapshots:
                folder = snapshots[-1]
                account_risk = pd.read_parquet(folder / "account_risk.parquet")
                account_features = pd.read_parquet(folder / "account_features.parquet")
                communities = pd.read_parquet(folder / "communities.parquet")

                # Build id lookups once instead of scanning the frame per row.
                risk_by_id = dict(
                    zip(
                        account_risk["account_id"].astype(str),
                        account_risk["account_risk"].astype(float),
                        strict=True,
                    )
                )
                feature_by_id = {
                    str(row["account_id"]): row
                    for row in account_features.to_dict(orient="records")
                }
                accounts_by_community: dict[str, list[str]] = {}
                for comm_account, comm_value in zip(
                    communities["account_id"].astype(str),
                    communities["community_id"].astype(str),
                    strict=True,
                ):
                    accounts_by_community.setdefault(comm_value, []).append(comm_account)

                acc_row = account_risk[account_risk["account_id"].astype(str) == account_id]
                feat_row = account_features[
                    account_features["account_id"].astype(str) == account_id
                ]
                comm_row = communities[communities["account_id"].astype(str) == account_id]

                if len(acc_row) > 0:
                    row = acc_row.iloc[0].to_dict()
                    feat = feat_row.iloc[0].to_dict() if len(feat_row) > 0 else None
                    comm = comm_row.iloc[0].to_dict() if len(comm_row) > 0 else None

                    # Handle reason_codes properly
                    reason_codes = []
                    if "reason_codes" in row:
                        rc = row["reason_codes"]
                        if rc is not None:
                            if isinstance(rc, str):
                                reason_codes = [rc]
                            elif hasattr(rc, "__iter__") and not isinstance(rc, str):
                                reason_codes = list(rc)

                    # Safe value extraction
                    def get_val(data, col, default=0):
                        if data is None or col not in data:
                            return default
                        val = data[col]
                        if val is None or (isinstance(val, float) and pd.isna(val)):
                            return default
                        return float(val)

                    def get_str(data, col):
                        if data is None or col not in data:
                            return None
                        val = data[col]
                        if val is None or (isinstance(val, float) and pd.isna(val)):
                            return None
                        return str(val)

                    # Get related accounts - same community, using prebuilt lookups
                    related_accounts = []
                    try:
                        if comm is not None and "community_id" in comm:
                            comm_id = str(comm["community_id"])
                            for peer_id in accounts_by_community.get(comm_id, []):
                                if peer_id == account_id or peer_id not in risk_by_id:
                                    continue
                                peer_risk = risk_by_id[peer_id]
                                peer_feat = feature_by_id.get(peer_id)
                                related_accounts.append(
                                    {
                                        "account_id": peer_id,
                                        "risk_category": "HIGH"
                                        if peer_risk >= 0.8
                                        else "MEDIUM"
                                        if peer_risk >= 0.5
                                        else "LOW",
                                        "in_degree": int(get_val(peer_feat, "in_degree", 0)),
                                        "out_degree": int(get_val(peer_feat, "out_degree", 0)),
                                    }
                                )
                                if len(related_accounts) >= 10:
                                    break
                    except Exception:
                        pass

                    account_risk_value = float(row["account_risk"])
                    pagerank_value = get_val(feat, "pagerank")
                    betweenness_value = get_val(feat, "betweenness")
                    in_degree_value = int(get_val(feat, "in_degree"))
                    out_degree_value = int(get_val(feat, "out_degree"))
                    fan_in_value = int(get_val(feat, "fan_in"))
                    fan_out_value = int(get_val(feat, "fan_out"))
                    two_hop_value = int(get_val(feat, "two_hop_reach"))
                    turnover_value = get_val(feat, "turnover_ratio")
                    timestamp = time.time()

                    # Algorithm results are computed from this account's own metrics.
                    algorithm_results = [
                        {
                            "name": "Account Risk Score",
                            "score": account_risk_value,
                            "threshold": 0.5,
                            "status": "flagged" if account_risk_value >= 0.5 else "safe",
                            "timestamp": timestamp,
                            "reason": "Hybrid score = 0.65 * ML transaction probability + 0.35 * graph risk",
                            "model_type": "Hybrid",
                            "metrics": {
                                "ml_probability": get_val(row, "ml_probability", 0.0),
                                "graph_risk": get_val(row, "graph_risk", account_risk_value),
                                "fan_in": fan_in_value,
                                "fan_out": fan_out_value,
                                "in_degree": in_degree_value,
                                "out_degree": out_degree_value,
                            },
                        },
                        {
                            "name": "PageRank Centrality",
                            "score": pagerank_value,
                            "threshold": 0.05,
                            "status": "flagged" if pagerank_value > 0.05 else "safe",
                            "timestamp": timestamp,
                            "reason": f"PageRank: {pagerank_value:.4f} - Importance in network flow",
                            "model_type": "Graph",
                            "metrics": {"pagerank": pagerank_value},
                        },
                        {
                            "name": "Betweenness Centrality",
                            "score": betweenness_value,
                            "threshold": 0.02,
                            "status": "flagged" if betweenness_value > 0.02 else "safe",
                            "timestamp": timestamp,
                            "reason": f"Betweenness: {betweenness_value:.4f} - Bridge/connector in network",
                            "model_type": "Graph",
                            "metrics": {"betweenness": betweenness_value},
                        },
                        {
                            "name": "Degree Analysis",
                            "score": min(1.0, (in_degree_value + out_degree_value) / 50),
                            "threshold": 0.3,
                            "status": "flagged"
                            if in_degree_value + out_degree_value > 15
                            else "safe",
                            "timestamp": timestamp,
                            "reason": f"In-Degree: {in_degree_value}, Out-Degree: {out_degree_value} - Connection pattern",
                            "model_type": "Graph",
                            "metrics": {
                                "in_degree": in_degree_value,
                                "out_degree": out_degree_value,
                            },
                        },
                        {
                            "name": "Two-Hop Reach Analysis",
                            "score": min(1.0, two_hop_value / 200),
                            "threshold": 0.2,
                            "status": "flagged" if two_hop_value > 40 else "safe",
                            "timestamp": timestamp,
                            "reason": f"Two-hop reach: {two_hop_value} accounts - Network influence",
                            "model_type": "Graph",
                            "metrics": {"two_hop_reach": two_hop_value},
                        },
                        {
                            "name": "Turnover Ratio Analysis",
                            "score": turnover_value,
                            "threshold": 0.8,
                            "status": "flagged" if abs(turnover_value - 1) < 0.25 else "safe",
                            "timestamp": timestamp,
                            "reason": f"Turnover: {turnover_value:.2f} - Fund flow pattern (near 1.0 = suspicious)",
                            "model_type": "Financial",
                            "metrics": {"turnover_ratio": turnover_value},
                        },
                    ]

                    return {
                        "account_id": account_id,
                        "account_risk": account_risk_value,
                        "ml_probability": get_val(row, "ml_probability", 0.0),
                        "graph_risk": get_val(row, "graph_risk", account_risk_value),
                        "risk_category": "HIGH"
                        if account_risk_value >= 0.8
                        else "MEDIUM"
                        if account_risk_value >= 0.5
                        else "LOW",
                        "reason_codes": reason_codes,
                        "community_id": get_str(comm, "community_id") if comm is not None else None,
                        "in_degree": in_degree_value,
                        "out_degree": out_degree_value,
                        "fan_in": fan_in_value,
                        "fan_out": fan_out_value,
                        "two_hop_reach": two_hop_value,
                        "in_amount": get_val(feat, "in_amount"),
                        "out_amount": get_val(feat, "out_amount"),
                        "turnover_ratio": turnover_value,
                        "pagerank": pagerank_value,
                        "betweenness": betweenness_value,
                        "source": "graph_files",
                        "algorithm_results": algorithm_results,
                        "transactions": [],
                        "related_accounts": related_accounts,
                    }
        except Exception as exc:
            logger.error(f"Failed to load account from graph files: {exc}")
            import traceback

            traceback.print_exc()
            raise HTTPException(
                status_code=500, detail=f"Failed to load account: {str(exc)}"
            ) from exc

    if not rows:
        raise HTTPException(status_code=404, detail="account not found")

    return {
        "account_id": account_id,
        "transaction_count": len(rows),
        "max_risk_score": max(r.risk_score for r in rows),
        "related_transaction_ids": [r.transaction_id for r in rows[:100]],
        "source": "database",
    }


@app.get("/fraud-rings")
def list_fraud_rings(
    limit: int = 100,
    offset: int = 0,
    dataset: str = "paysim",
) -> dict:
    """List fraud rings (communities) with pagination for performance."""
    if dataset not in {"synthetic", "paysim", "ieee-cis"}:
        raise HTTPException(status_code=422, detail="unsupported dataset")
    base = get_settings().data_dir / "processed" / dataset / "graph" / "snapshots"
    snapshots = (
        sorted((p for p in base.iterdir() if p.is_dir()), key=lambda p: float(p.name))
        if base.exists()
        else []
    )
    if not snapshots:
        raise HTTPException(status_code=404, detail="graph snapshot not found")
    path = snapshots[-1] / "community_risk.json"
    if not path.exists():
        return {"communities": [], "total": 0, "limit": limit, "offset": offset}

    all_communities = json.loads(path.read_text(encoding="utf-8"))

    # Sort by risk score descending
    all_communities.sort(key=lambda x: x.get("risk_score", 0), reverse=True)

    # Apply pagination
    total = len(all_communities)
    paginated = all_communities[offset : offset + limit]

    return {
        "communities": paginated,
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@app.get("/graph/{account_id}")
def account_graph(account_id: str, dataset: str = "paysim", hops: int = 2) -> dict:
    """Get graph data for account visualization - optimized for large datasets."""
    try:
        import networkx as nx
        import pandas as pd

        base = get_settings().data_dir / "interim" / dataset
        tx_path = base / "transactions.parquet"

        if not tx_path.exists():
            raise HTTPException(status_code=404, detail="transaction data not found")

        # Read only the columns the graph needs, then filter in memory.
        tx = pd.read_parquet(
            tx_path,
            columns=["transaction_id", "amount", "tx_type", "source_account", "dest_account"],
        )
        source_text = tx["source_account"].astype(str)
        dest_text = tx["dest_account"].astype(str)

        graph = nx.MultiDiGraph()
        tx_subset = tx[source_text.eq(account_id) | dest_text.eq(account_id)].head(10000)

        # Add edges from direct transactions
        for row in tx_subset.itertuples(index=False):
            src, dst = getattr(row, "source_account", None), getattr(row, "dest_account", None)
            if pd.isna(src) or pd.isna(dst):
                continue
            src, dst = str(src), str(dst)
            graph.add_edge(
                src,
                dst,
                **{
                    "transaction_id": str(row.transaction_id),
                    "amount": float(row.amount),
                    "tx_type": str(row.tx_type),
                },
            )

        # For hops=1, stop here - no expansion needed
        if hops == 1:
            pass
        else:
            # Expand to neighbors - bounded to keep the response small.
            current_neighbors = set(graph.nodes()) - {account_id}
            max_additional_neighbors = 50
            for _ in range(1, hops):
                if len(current_neighbors) == 0 or max_additional_neighbors <= 0:
                    break
                neighbor_accounts = list(current_neighbors)[:20]
                neighbor_set = set(neighbor_accounts)
                tx_neighbors = tx[
                    source_text.isin(neighbor_accounts) | dest_text.isin(neighbor_accounts)
                ].head(5000)

                added_this_hop = 0
                for row in tx_neighbors.itertuples(index=False):
                    src, dst = (
                        getattr(row, "source_account", None),
                        getattr(row, "dest_account", None),
                    )
                    if pd.isna(src) or pd.isna(dst):
                        continue
                    src, dst = str(src), str(dst)
                    if src not in graph.nodes():
                        added_this_hop += 1
                    if dst not in graph.nodes():
                        added_this_hop += 1
                    graph.add_edge(
                        src,
                        dst,
                        **{
                            "transaction_id": str(row.transaction_id),
                            "amount": float(row.amount),
                            "tx_type": str(row.tx_type),
                        },
                    )
                    if added_this_hop >= max_additional_neighbors:
                        break

                max_additional_neighbors -= added_this_hop
                current_neighbors = set(graph.nodes()) - {account_id} - neighbor_set
                if not current_neighbors:
                    break

        # Limit graph size for visualization - hard limit at 100 nodes
        if graph.number_of_nodes() > 100:
            # Keep only the highest-degree nodes around the account
            degrees = dict(graph.degree())
            sorted_nodes = sorted(degrees.items(), key=lambda x: x[1], reverse=True)
            # Keep account + top 99 other nodes
            keep_nodes = {account_id} | {n for n, _ in sorted_nodes[:99]}
            graph = graph.subgraph(keep_nodes)

        # Load account risk data - use chunked reading for large risk files
        graph_base = get_settings().data_dir / "processed" / dataset / "graph" / "snapshots"
        snapshots = (
            sorted((p for p in graph_base.iterdir() if p.is_dir()), key=lambda p: float(p.name))
            if graph_base.exists()
            else []
        )
        account_risk = {}
        if snapshots:
            folder = snapshots[-1]
            risk_path = folder / "account_risk.parquet"
            if risk_path.exists():
                needed_accounts = {str(node) for node in graph.nodes()}
                risk_df = pd.read_parquet(risk_path, columns=["account_id", "account_risk"])
                risk_df = risk_df[risk_df["account_id"].astype(str).isin(needed_accounts)]
                for acc_id, risk_value in zip(
                    risk_df["account_id"].astype(str),
                    risk_df["account_risk"].astype(float),
                    strict=True,
                ):
                    account_risk[acc_id] = {
                        "risk": float(risk_value),
                        "risk_category": "HIGH"
                        if risk_value >= 0.8
                        else "MEDIUM"
                        if risk_value >= 0.5
                        else "LOW",
                    }

        # Convert to visualization format
        nodes_data = []
        for node in graph.nodes():
            risk_info = account_risk.get(node, {"risk": 0.0, "risk_category": "LOW"})
            nodes_data.append(
                {
                    "id": node,
                    "label": node,
                    "risk": risk_info["risk"],
                    "risk_category": risk_info["risk_category"],
                    "is_central": node == account_id,
                }
            )

        edges_data = []
        for src, dst, data in graph.edges(data=True):
            edges_data.append(
                {
                    "from": src,
                    "to": dst,
                    "amount": data.get("amount", 0),
                    "tx_type": data.get("tx_type", "TRANSFER"),
                }
            )

        return {
            "nodes": nodes_data,
            "edges": edges_data,
            "total_nodes": len(nodes_data),
            "total_edges": len(edges_data),
        }

    except Exception as exc:
        logger.error(f"Failed to generate graph data: {exc}")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/alerts", response_model=list[AlertResponse])
def list_alerts(status: str | None = None, session: Session = SessionDep) -> list[Alert]:
    query = select(Alert).order_by(Alert.created_at.desc())
    if status:
        query = query.where(Alert.status == status)
    return list(session.scalars(query.limit(1000)))


@app.post("/alerts/{alert_id}/review", response_model=AlertResponse)
def review_alert(
    alert_id: int, payload: AlertStatusRequest, session: Session = SessionDep
) -> Alert:
    alert = session.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="alert not found")
    allowed = {
        "NEW": {"IN_REVIEW"},
        "IN_REVIEW": {"CONFIRMED", "CLEARED", "ESCALATED"},
        "ESCALATED": {"IN_REVIEW", "CONFIRMED", "CLEARED"},
    }
    if payload.status not in allowed.get(alert.status, set()):
        raise HTTPException(
            status_code=409, detail=f"invalid transition {alert.status} -> {payload.status}"
        )
    session.add(
        AlertReview(
            alert_id=alert.id,
            previous_status=alert.status,
            new_status=payload.status,
            analyst=payload.analyst,
            note=payload.note,
        )
    )
    alert.status = payload.status
    session.commit()
    session.refresh(alert)
    return alert


@app.get("/alerts/{alert_id}/history")
def alert_history(alert_id: int, session: Session = SessionDep) -> list[dict]:
    if session.get(Alert, alert_id) is None:
        raise HTTPException(status_code=404, detail="alert not found")
    reviews = session.scalars(
        select(AlertReview).where(AlertReview.alert_id == alert_id).order_by(AlertReview.created_at)
    )
    return [
        {
            "previous_status": r.previous_status,
            "new_status": r.new_status,
            "analyst": r.analyst,
            "note": r.note,
            "created_at": r.created_at,
        }
        for r in reviews
    ]
