"""Enhanced KYC-style analyst dashboard for fraud ring and mule account investigation."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import networkx as nx
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from fraud_platform.common.config import get_settings

# Custom CSS for KYC-style dark theme
st.markdown(
    """
<style>
    /* Main theme colors */
    :root {
        --bg-primary: #0d1117;
        --bg-secondary: #161b22;
        --bg-tertiary: #21262d;
        --text-primary: #e6edf3;
        --text-secondary: #8b949e;
        --accent-green: #00d685;
        --accent-green-dim: rgba(0, 214, 133, 0.15);
        --accent-red: #ff6b6b;
        --accent-orange: #ffa726;
        --border-color: #30363d;
    }

    /* Sidebar styling */
    [data-testid="stSidebar"] {
        background-color: var(--bg-secondary);
        border-right: 1px solid var(--border-color);
    }

    [data-testid="stSidebar"] > div:first-child {
        background-color: var(--bg-secondary);
    }

    /* Main content area */
    .stApp {
        background-color: var(--bg-primary);
    }

    /* Headers and text */
    h1, h2, h3, h4, h5, h6 {
        color: var(--text-primary) !important;
    }

    .stMarkdown {
        color: var(--text-secondary);
    }

    /* Metric cards */
    [data-testid="stMetric"] {
        background-color: var(--bg-tertiary);
        border: 1px solid var(--border-color);
        border-radius: 8px;
        padding: 16px;
    }

    [data-testid="stMetricLabel"] {
        color: var(--text-secondary);
    }

    [data-testid="stMetricValue"] {
        color: var(--text-primary);
    }

    /* Dataframes */
    .dataframe {
        background-color: var(--bg-tertiary);
        color: var(--text-primary);
    }

    /* Buttons */
    .stButton > button {
        background-color: var(--accent-green);
        color: var(--bg-primary);
        border: none;
        border-radius: 6px;
        font-weight: 600;
        transition: all 0.2s;
    }

    .stButton > button:hover {
        background-color: #00b574;
    }

    .stButton > button[kind="secondary"] {
        background-color: var(--bg-tertiary);
        color: var(--text-primary);
        border: 1px solid var(--border-color);
    }

    /* Tabs */
    [data-testid="stTabs"] {
        background-color: var(--bg-secondary);
    }

    [data-testid="stTab"] {
        background-color: var(--bg-tertiary);
        color: var(--text-secondary);
    }

    [data-testid="stTab"][aria-selected="true"] {
        background-color: var(--accent-green-dim);
        color: var(--accent-green);
        border-bottom: 2px solid var(--accent-green);
    }

    /* Selectbox and inputs */
    [data-testid="stSelectbox"] > div > div {
        background-color: var(--bg-tertiary);
        color: var(--text-primary);
    }

    [data-testid="stTextInput"] > div > div > input {
        background-color: var(--bg-tertiary);
        color: var(--text-primary);
    }

    /* Info boxes */
    .stInfo {
        background-color: var(--accent-green-dim);
        border-left: 3px solid var(--accent-green);
    }

    /* Success box */
    .stSuccess {
        background-color: rgba(0, 214, 133, 0.1);
        border-left: 3px solid var(--accent-green);
    }

    /* Warning box */
    .stWarning {
        background-color: rgba(255, 167, 38, 0.1);
        border-left: 3px solid var(--accent-orange);
    }

    /* Error box */
    .stError {
        background-color: rgba(255, 107, 107, 0.1);
        border-left: 3px solid var(--accent-red);
    }

    /* Expandable sections */
    .streamlit-expanderHeader {
        background-color: var(--bg-tertiary);
        color: var(--text-primary);
    }

    /* Plotly charts */
    .js-plotly-plot {
        background-color: var(--bg-tertiary);
    }
</style>
""",
    unsafe_allow_html=True,
)

settings = get_settings()
st.set_page_config(
    page_title="KYC Hub - Mule Detection",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_data(ttl=60)
def load_transactions(dataset: str) -> pd.DataFrame:
    path = settings.data_dir / "interim" / dataset / "transactions.parquet"
    if not path.exists():
        return pd.DataFrame()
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


def render_sidebar() -> str:
    """Render KYC-style sidebar navigation."""
    with st.sidebar:
        st.markdown("### KYC Hub")
        st.markdown("Mule Detection Platform")
        st.markdown("---")

        # Dataset selector
        dataset = st.selectbox("Dataset", ["synthetic", "paysim", "ieee-cis"])

        st.markdown("---")

        # Workspace section
        st.markdown("#### 🏠 Workspace")
        st.markdown("- [Home](#)")
        st.markdown("- [Data Hub](#)")

        # AML Screening section
        st.markdown("#### 🔍 AML Screening")
        st.markdown("- [Recent Investigations](#) `927`")
        st.markdown("- [AML Alerts](#) `247`")

        # Cases section
        st.markdown("#### 📋 Cases")
        st.markdown("- **Case Management**")
        st.markdown("- [Open Cases](#) `34`")
        st.markdown("- [My Cases](#) `12`")
        st.markdown("- [SAR/STR Queue](#)")

        # System section
        st.markdown("#### ⚙️ System")
        st.markdown("- [Reports](#)")
        st.markdown("- [Settings](#)")

        st.markdown("---")
        st.caption("Graph-Based Fraud Intelligence")

    return dataset


def render_case_header(case_id: str, case_title: str, dataset: str) -> None:
    """Render case header with status, assignee, entities, SLA."""
    col1, col2, col3, col4, col5 = st.columns([2, 1, 1, 1, 1])

    with col1:
        st.markdown(f"### {case_id}")
        st.markdown(f"**{case_title}**")

    with col2:
        status_color = "#ffa726"
        st.markdown(
            f"""
            <div style="
                background-color: {status_color};
                color: #000;
                padding: 4px 12px;
                border-radius: 4px;
                font-weight: 600;
                text-align: center;
                font-size: 12px;
            ">
                IN PROGRESS L2 Review
            </div>
            """,
            unsafe_allow_html=True,
        )

    with col3:
        st.metric("Opened", "Dec 14, 2026")

    with col4:
        st.metric("Assignee", "Analyst A")

    with col5:
        st.metric("Entities", "4")

    # Second row
    col1, col2, col3, col4 = st.columns([1, 1, 1, 2])

    with col1:
        st.metric("Linked Alerts", "24")

    with col2:
        st.metric("Community ID", "community-000042")

    with col3:
        sla_hours = 18
        st.metric("SLA", f"{sla_hours}h remaining")

    with col4:
        col_btn1, col_btn2, col_btn3 = st.columns(3)
        with col_btn1:
            st.button("Export STR", key="export_str")
        with col_btn2:
            st.button("Escalate", key="escalate")
        with col_btn3:
            st.button("Resolve", key="resolve")

    st.markdown("---")


def render_entity_network_graph(account: str, tx: pd.DataFrame) -> None:
    """Render entity network visualization."""
    st.subheader("Entity Network")

    related = tx[(tx.source_account == account) | (tx.dest_account == account)]
    sample = related.head(100)

    if sample.empty:
        st.info("No related transactions found")
        return

    graph = nx.Graph()
    graph.add_edges_from(
        (str(event.source_account), str(event.dest_account))
        for event in sample.itertuples(index=False)
        if pd.notna(event.source_account) and pd.notna(event.dest_account)
    )

    if graph.number_of_edges() == 0:
        st.info("No graph edges to display")
        return

    positions = nx.spring_layout(graph, seed=42, iterations=50)
    edge_x, edge_y = [], []
    for source, destination in graph.edges():
        edge_x.extend([positions[source][0], positions[destination][0], None])
        edge_y.extend([positions[source][1], positions[destination][1], None])

    edge_trace = go.Scatter(
        x=edge_x,
        y=edge_y,
        mode="lines",
        hoverinfo="none",
        line={"width": 1, "color": "#30363d"},
    )

    node_x = [positions[node][0] for node in graph.nodes()]
    node_y = [positions[node][1] for node in graph.nodes()]
    node_colors = [
        "#ff6b6b"
        if node == account
        else "#00d685"
        if len(list(graph.neighbors(node))) > 3
        else "#58a6ff"
        for node in graph.nodes()
    ]

    node_trace = go.Scatter(
        x=node_x,
        y=node_y,
        mode="markers+text",
        text=[node[:8] + "..." if len(node) > 8 else node for node in graph.nodes()],
        textposition="top center",
        textfont={"size": 10, "color": "#e6edf3"},
        hoverinfo="text",
        hovertext=[
            f"Account: {node}<br>Connections: {len(list(graph.neighbors(node)))}"
            for node in graph.nodes()
        ],
        marker={
            "size": [15 if node == account else 10 for node in graph.nodes()],
            "color": node_colors,
            "line": {"width": 2, "color": "#21262d"},
        },
    )

    figure = go.Figure(data=[edge_trace, node_trace]).update_layout(
        title="Account Relationship Network",
        showlegend=False,
        margin={"l": 10, "r": 10, "t": 40, "b": 10},
        paper_bgcolor="#161b22",
        plot_bgcolor="#161b22",
        font={"color": "#e6edf3"},
    )

    st.plotly_chart(figure, use_container_width=True)


def render_investigation_timeline() -> None:
    """Render investigation timeline."""
    st.subheader("Investigation Timeline")

    events = [
        {
            "time": "2026-12-14 14:30",
            "event": "Alert triggered: High fan-in detected",
            "type": "alert",
        },
        {"time": "2026-12-14 15:00", "event": "Case created: CASE-2026-0412", "type": "case"},
        {
            "time": "2026-12-14 15:30",
            "event": "Initial analysis: 14 linked accounts identified",
            "type": "analysis",
        },
        {
            "time": "2026-12-14 16:00",
            "event": "Community detection: Whitford mule ring surfaced",
            "type": "analysis",
        },
        {
            "time": "2026-12-14 16:30",
            "event": "Evidence collected: 24 adverse media hits",
            "type": "evidence",
        },
        {"time": "2026-12-14 17:00", "event": "Assigned to L2 Review", "type": "status"},
    ]

    for i, event in enumerate(events):
        icon = (
            "🚨"
            if event["type"] == "alert"
            else "📋"
            if event["type"] == "case"
            else "🔬"
            if event["type"] == "analysis"
            else "📄"
            if event["type"] == "evidence"
            else "📊"
        )

        with st.expander(f"{icon} {event['time']} - {event['event']}", expanded=(i == 0)):
            st.write(f"**Event Type:** {event['type'].title()}")
            st.write(f"**Timestamp:** {event['time']}")
            st.write(f"**Description:** {event['event']}")


def render_evidence_pool() -> None:
    """Render evidence pool with document cards."""
    st.subheader("Evidence Pool")

    evidence = [
        {
            "type": "document",
            "title": "Account Profile - A001",
            "source": "Internal",
            "date": "2026-12-14",
        },
        {
            "type": "news",
            "title": "Whitford fraud scheme investigation",
            "source": "Reuters",
            "date": "2026-12-10",
        },
        {"type": "alert", "title": "SAR-2026-0892", "source": "System", "date": "2026-12-12"},
        {
            "type": "document",
            "title": "Transaction Report Q4",
            "source": "Internal",
            "date": "2026-12-14",
        },
        {
            "type": "news",
            "title": "Money laundering ring busted",
            "source": "AP News",
            "date": "2026-12-08",
        },
        {
            "type": "alert",
            "title": "AML Alert - High Risk",
            "source": "System",
            "date": "2026-12-13",
        },
    ]

    cols = st.columns(3)
    for i, item in enumerate(evidence):
        with cols[i % 3]:
            icon = "📄" if item["type"] == "document" else "📰" if item["type"] == "news" else "🚨"
            st.markdown(
                f"""
                <div style="
                    background-color: #21262d;
                    border: 1px solid #30363d;
                    border-radius: 8px;
                    padding: 16px;
                    margin-bottom: 12px;
                ">
                    <div style="font-size: 24px; margin-bottom: 8px;">{icon}</div>
                    <div style="font-weight: 600; color: #e6edf3; margin-bottom: 4px;">{item["title"]}</div>
                    <div style="font-size: 12px; color: #8b949e;">Source: {item["source"]}</div>
                    <div style="font-size: 12px; color: #8b949e;">Date: {item["date"]}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def render_ring_cluster_modal(account_risk: pd.DataFrame) -> None:
    """Render ring cluster analysis modal."""
    st.subheader("Ring Cluster Analysis")

    col1, col2, col3 = st.columns(3)

    with col1:
        st.metric("Linked Accounts", "14")

    with col2:
        st.metric("Outbound Overlap", "11")

    with col3:
        st.metric("Inflow (30D)", "$2.4M")

    st.markdown("---")

    # Create circular graph visualization
    center_node = "MW"
    linked_accounts = [f"A{i}" for i in range(1, 15)]

    import math

    angles = [2 * math.pi * i / len(linked_accounts) for i in range(len(linked_accounts))]
    radius = 1.0

    center_x, center_y = 0, 0
    outer_x = [radius * math.cos(a) for a in angles]
    outer_y = [radius * math.sin(a) for a in angles]

    edge_x, edge_y = [], []
    for ox, oy in zip(outer_x, outer_y, strict=False):
        edge_x.extend([center_x, ox, None])
        edge_y.extend([center_y, oy, None])

    edge_trace = go.Scatter(
        x=edge_x,
        y=edge_y,
        mode="lines",
        line={"width": 1, "color": "#30363d"},
        hoverinfo="none",
    )

    center_trace = go.Scatter(
        x=[center_x],
        y=[center_y],
        mode="markers+text",
        text=[center_node],
        textposition="middle center",
        textfont={"size": 16, "color": "#fff"},
        marker={"size": 30, "color": "#ff6b6b", "line": {"width": 2, "color": "#21262d"}},
        hoverinfo="text",
        hovertext=["Central Mule Account"],
    )

    outer_trace = go.Scatter(
        x=outer_x,
        y=outer_y,
        mode="markers+text",
        text=linked_accounts,
        textposition="top center",
        textfont={"size": 10, "color": "#e6edf3"},
        marker={"size": 15, "color": "#00d685", "line": {"width": 2, "color": "#21262d"}},
        hoverinfo="text",
        hovertext=[f"Account: {acc}<br>Risk: High" for acc in linked_accounts],
    )

    figure = go.Figure(data=[edge_trace, center_trace, outer_trace]).update_layout(
        title="Ring Surface Cluster FP-A7C4",
        showlegend=False,
        margin={"l": 10, "r": 10, "t": 40, "b": 10},
        paper_bgcolor="#161b22",
        plot_bgcolor="#161b22",
        font={"color": "#e6edf3"},
        xaxis={"showgrid": False, "showticklabels": False, "zeroline": False},
        yaxis={"showgrid": False, "showticklabels": False, "zeroline": False},
    )

    st.plotly_chart(figure, use_container_width=True)

    col1, col2 = st.columns(2)
    with col1:
        st.button("Block & Cascade", type="primary", key="block_cascade")
    with col2:
        st.button("Open Case", key="open_case_ring")


def main() -> None:
    dataset = render_sidebar()

    tx = load_transactions(dataset)
    features, assignments, account_risk = load_graph(dataset)

    if tx.empty:
        st.info(
            f"No canonical {dataset} data found. Run `scripts/ingest_data.py --dataset {dataset}` first."
        )
        return

    # Case Management View
    case_id = "CASE-2026-0412"
    case_title = "Whitford mule ring (14 linked accounts)"
    render_case_header(case_id, case_title, dataset)

    # Tabbed navigation
    tabs = st.tabs(
        [
            "Overview",
            "Entities (4)",
            "Adverse Media (24)",
            "Transactions",
            "Documents",
            "Network",
        ]
    )

    with tabs[0]:
        # Overview tab
        col1, col2, col3 = st.columns(3)
        col1.metric("Total Transactions", f"{len(tx):,}")
        col2.metric("Fraud Labels", f"{int(tx.label_fraud.fillna(False).sum()):,}")
        accounts = (
            pd.concat([tx.source_account, tx.dest_account], ignore_index=True).dropna().nunique()
        )
        col3.metric("Unique Accounts", f"{accounts:,}")

        st.markdown("---")

        col1, col2 = st.columns(2)
        with col1:
            render_entity_network_graph(
                account_risk.iloc[0].account_id if not account_risk.empty else "A001", tx
            )
        with col2:
            render_investigation_timeline()

        st.markdown("---")
        render_evidence_pool()

    with tabs[1]:
        # Entities tab
        if account_risk.empty:
            st.info("Build graph features first with `scripts/build_graph.py`.")
        else:
            account = st.selectbox("Select Account", account_risk.account_id.sort_values().tolist())
            row = account_risk[account_risk.account_id == account].iloc[0]
            col1, col2 = st.columns(2)
            with col1:
                st.metric("Account Risk Score", f"{row.account_risk:.3f}")
            with col2:
                risk_cat = (
                    "HIGH"
                    if row.account_risk >= 0.8
                    else "MEDIUM"
                    if row.account_risk >= 0.5
                    else "LOW"
                )
                color = (
                    "#ff6b6b"
                    if risk_cat == "HIGH"
                    else "#ffa726"
                    if risk_cat == "MEDIUM"
                    else "#00d685"
                )
                st.markdown(
                    f"""
                    <div style="
                        background-color: {color};
                        color: #000;
                        padding: 8px 16px;
                        border-radius: 4px;
                        font-weight: 600;
                        text-align: center;
                    ">
                        {risk_cat} RISK
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            st.write("**Reason Codes:**", row.reason_codes)
            st.dataframe(features[features.account_id == account], use_container_width=True)

    with tabs[2]:
        # Adverse Media tab
        st.info(
            "Adverse media integration pending. This will show news/articles linked to entities."
        )

    with tabs[3]:
        # Transactions tab
        query = st.text_input("Search Transaction ID or Account")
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
            view.drop(columns=["attributes"], errors="ignore").head(500), use_container_width=True
        )

    with tabs[4]:
        # Documents tab
        st.info("Document management pending. This will show uploaded documents and evidence.")

    with tabs[5]:
        # Network tab - Ring Cluster Analysis
        if not account_risk.empty:
            render_ring_cluster_modal(account_risk)
        else:
            st.info("No account risk data available. Run `scripts/build_graph.py` first.")


if __name__ == "__main__":
    main()
