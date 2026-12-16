"""Local analyst dashboard for transaction, account, community, and alert review."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import networkx as nx
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from fraud_platform.common.config import get_settings

settings = get_settings()
st.set_page_config(page_title="Fraud Intelligence", page_icon="🔎", layout="wide")
st.title("Graph-Based Fraud Intelligence")
st.caption(
    "Research and synthetic-data investigation console. Scores are triage signals, not determinations."
)


@st.cache_data(ttl=60)
def load_transactions(dataset: str) -> pd.DataFrame:
    path = settings.data_dir / "interim" / dataset / "transactions.parquet"
    if not path.exists():
        return pd.DataFrame()
    # Exclude heavy columns that cause memory issues
    exclude = {"attributes", "label_mule", "fraud_ring_id", "entity_role", "scenario_id"}
    import pyarrow.parquet as pq
    table = pq.read_table(path)
    cols = [c for c in table.column_names if c not in exclude]
    return pd.read_parquet(path, columns=cols)


@st.cache_data(ttl=60)
def load_graph(dataset: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    base = settings.data_dir / "processed" / dataset / "graph" / "snapshots"
    dirs = (
        sorted((p for p in base.iterdir() if p.is_dir()), key=lambda p: float(p.name))
        if base.exists()
        else []
    )
    if not dirs:
        return pd.DataFrame(), pd.DataFrame(), pd.DataFrame()
    folder = dirs[-1]

    def read(name: str) -> pd.DataFrame:
        return pd.read_parquet(folder / name) if (folder / name).exists() else pd.DataFrame()

    return (
        read("account_features.parquet"),
        read("communities.parquet"),
        read("account_risk.parquet"),
    )


dataset = st.sidebar.selectbox("Dataset", ["paysim", "synthetic", "ieee-cis"])
tx = load_transactions(dataset)
tabs = st.tabs(
    [
        "Overview",
        "Transactions",
        "Account investigation",
        "Communities",
        "Alerts",
        "Model monitoring",
        "Data quality",
    ]
)

with tabs[0]:
    if tx.empty:
        st.info(f"No canonical {dataset} data found. Run scripts/ingest_data.py first.")
    else:
        c1, c2, c3 = st.columns(3)
        c1.metric("Transactions", f"{len(tx):,}")
        c2.metric("Fraud labels", f"{int(tx.label_fraud.fillna(False).sum()):,}")
        accounts = (
            pd.concat([tx.source_account, tx.dest_account], ignore_index=True).dropna().nunique()
        )
        c3.metric("Accounts", f"{accounts:,}")
        if "label_fraud" in tx and tx.label_fraud.notna().any():
            chart = tx.groupby("event_time", as_index=False).agg(
                transactions=("transaction_id", "count"), fraud=("label_fraud", "sum")
            )
            st.plotly_chart(
                px.line(
                    chart,
                    x="event_time",
                    y=["transactions", "fraud"],
                    title="Transactions by event time",
                ),
                width="stretch",
            )
        st.caption("Graph snapshot metrics use events strictly earlier than their recorded cutoff.")

with tabs[1]:
    if tx.empty:
        st.info("Ingest a dataset to explore transactions.")
    else:
        query = st.text_input("Search transaction ID or account")
        view = tx
        if query:
            mask = view.transaction_id.astype(str).str.contains(query, case=False, regex=False)
            mask |= (
                view.source_account.fillna("")
                .astype(str)
                .str.contains(query, case=False, regex=False)
            )
            mask |= (
                view.dest_account.fillna("")
                .astype(str)
                .str.contains(query, case=False, regex=False)
            )
            view = view[mask]
        st.dataframe(
            view.drop(columns=["attributes"], errors="ignore").head(500), width="stretch"
        )
        st.subheader("Scored transactions from the API")
        try:
            import httpx

            api_url = os.getenv("FRAUD_API_URL", "http://127.0.0.1:8000")
            response = httpx.get(f"{api_url}/transactions", timeout=5)
            response.raise_for_status()
            scored = pd.DataFrame(response.json())
            if scored.empty:
                st.info("No API predictions have been recorded yet.")
            else:
                st.dataframe(scored, width="stretch")
        except Exception as exc:
            st.info(f"Start the API to load scored transactions ({type(exc).__name__}).")

with tabs[2]:
    features, assignments, account_risk = load_graph(dataset)
    if account_risk.empty:
        st.info("Build graph features first with scripts/build_graph.py.")
    else:
        account = st.selectbox("Account", account_risk.account_id.sort_values().tolist())
        row = account_risk[account_risk.account_id == account].iloc[0]
        st.metric("Heuristic account risk", f"{row.account_risk:.3f}")
        st.write("Reason codes", row.reason_codes)
        details = features[features.account_id == account]
        if not details.empty:
            st.dataframe(details, width="stretch")
        if not tx.empty:
            related = tx[(tx.source_account == account) | (tx.dest_account == account)]
            st.dataframe(
                related.drop(columns=["attributes"], errors="ignore").head(200),
                width="stretch",
            )
            sample = related.head(100)
            graph = nx.Graph()
            graph.add_edges_from(
                (str(event.source_account), str(event.dest_account))
                for event in sample.itertuples(index=False)
                if pd.notna(event.source_account) and pd.notna(event.dest_account)
            )
            if graph.number_of_edges():
                positions = nx.spring_layout(graph, seed=42, iterations=30)
                edge_x, edge_y = [], []
                for source, destination in graph.edges():
                    edge_x.extend([positions[source][0], positions[destination][0], None])
                    edge_y.extend([positions[source][1], positions[destination][1], None])
                edge_trace = go.Scatter(
                    x=edge_x,
                    y=edge_y,
                    mode="lines",
                    hoverinfo="none",
                    line={"width": 1, "color": "#8993a4"},
                )
                node_trace = go.Scatter(
                    x=[positions[node][0] for node in graph.nodes()],
                    y=[positions[node][1] for node in graph.nodes()],
                    mode="markers+text",
                    text=[node for node in graph.nodes()],
                    textposition="top center",
                    hoverinfo="text",
                    marker={
                        "size": 10,
                        "color": [
                            "#dc2626" if node == account else "#2563eb" for node in graph.nodes()
                        ],
                    },
                )
                figure = go.Figure(data=[edge_trace, node_trace]).update_layout(
                    title="Recent transaction neighborhood",
                    showlegend=False,
                    margin={"l": 10, "r": 10, "t": 40, "b": 10},
                )
                st.plotly_chart(figure, width="stretch")

with tabs[3]:
    if assignments.empty:
        st.info("Build graph snapshots before investigating communities.")
    else:
        risk_path = (
            settings.data_dir
            / "processed"
            / dataset
            / "graph"
            / "snapshots"
            / str(int(assignments.cutoff.iloc[0]))
            / "community_risk.json"
        )
        if risk_path.exists():
            communities = pd.read_json(risk_path)
            st.dataframe(
                communities.sort_values("risk_score", ascending=False).head(100),
                width="stretch",
            )
        community_id = st.selectbox("Community", assignments.community_id.unique().tolist())
        members = assignments[assignments.community_id == community_id].merge(
            account_risk, on=["account_id", "cutoff"], how="left"
        )
        st.dataframe(members.sort_values("account_risk", ascending=False), width="stretch")

with tabs[4]:
    try:
        import httpx

        api_url = os.getenv("FRAUD_API_URL", "http://127.0.0.1:8000")
        notification_response = httpx.get(f"{api_url}/notifications/status", timeout=5)
        notification_response.raise_for_status()
        notification_status = notification_response.json()
        if notification_status["configured"]:
            st.success(f"Email alerts enabled to {notification_status['recipient']} via Gmail.")
        else:
            st.info(
                "Email alerts are not configured. Run scripts/configure_gmail_alerts.py "
                "to authorize Gmail locally."
            )
        response = httpx.get(f"{api_url}/alerts", timeout=5)
        response.raise_for_status()
        alert_rows = response.json()
        st.dataframe(pd.DataFrame(alert_rows), width="stretch")
        if alert_rows:
            chosen = st.selectbox("Alert ID", [r["id"] for r in alert_rows])
            status = st.selectbox("New status", ["IN_REVIEW", "CONFIRMED", "CLEARED", "ESCALATED"])
            analyst = st.text_input("Analyst", "local-analyst")
            note = st.text_area("Review note")
            if st.button("Record review"):
                response = httpx.post(
                    f"{api_url}/alerts/{chosen}/review",
                    json={"status": status, "analyst": analyst, "note": note},
                    timeout=5,
                )
                if response.is_success:
                    st.success("Review recorded")
                else:
                    st.error(response.text)
    except Exception as exc:
        st.info(
            f"No alert database is available yet. Start the API to enable alert review ({type(exc).__name__})."
        )

with tabs[5]:
    report_dir = settings.report_dir / "experiments" / dataset
    reports = []
    if report_dir.exists():
        for path in report_dir.glob("*_report.json"):
            reports.append(json.loads(path.read_text(encoding="utf-8")))
    if reports:
        frame = pd.DataFrame([{"model": r["model_name"], **r.get("metrics", {})} for r in reports])
        st.dataframe(frame, width="stretch")
        if "pr_auc" in frame:
            st.plotly_chart(
                px.bar(frame, x="model", y="pr_auc", title="Validation PR-AUC"),
                width="stretch",
            )
    else:
        st.info("No experiment reports found. Train the transaction baselines first.")

with tabs[6]:
    report_name = "ieee_cis" if dataset == "ieee-cis" else dataset
    quality_path = settings.report_dir / "data_quality" / f"{report_name}_quality.json"
    if quality_path.exists():
        quality_report = json.loads(quality_path.read_text(encoding="utf-8"))
        c1, c2, c3 = st.columns(3)
        c1.metric("Input rows", f"{quality_report.get('input_rows', 0):,}")
        c2.metric("Valid rows", f"{quality_report.get('valid_rows', 0):,}")
        c3.metric("Rejected rows", f"{quality_report.get('rejected_rows', 0):,}")
        st.json(quality_report.get("checks", {}))
    else:
        st.info(f"No data quality report found at {quality_path}.")
