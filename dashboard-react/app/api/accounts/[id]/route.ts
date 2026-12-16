import { NextResponse } from "next/server"

export async function GET(
  request: Request,
  { params }: { params: { id: string } }
) {
  // Decode in case the route parameter is still URL-encoded (for example acct%3AC123).
  const accountId = decodeURIComponent(params.id)
  const { searchParams } = new URL(request.url)
  const dataset = searchParams.get("dataset") || "paysim"

  try {
    // Fetch from Python API
    const apiUrl = process.env.PYTHON_API_URL || "http://127.0.0.1:8001"
    const response = await fetch(
      `${apiUrl}/accounts/${encodeURIComponent(accountId)}?dataset=${dataset}`,
      { cache: "no-store" }
    )

    if (!response.ok) {
      console.error(`API returned ${response.status} for account ${accountId}`)
      throw new Error(`API returned ${response.status}`)
    }

    const data = await response.json()

    // Fetch related transactions and graph data in parallel
    const [txResponse, graphResponse] = await Promise.all([
      fetch(`${apiUrl}/transactions?limit=100`, { cache: "no-store" }),
      fetch(
        `${apiUrl}/graph/${encodeURIComponent(accountId)}?dataset=${dataset}&hops=1`,
        { cache: "no-store" }
      ),
    ])
    const transactions = txResponse.ok ? await txResponse.json() : []
    const graphData = graphResponse.ok
      ? await graphResponse.json()
      : { nodes: [], edges: [] }

    const now = Date.now() / 1000
    const accountRisk = Number(data.account_risk || 0)
    const pagerank = Number(data.pagerank || 0)
    const betweenness = Number(data.betweenness || 0)
    const inDegree = Number(data.in_degree || 0)
    const outDegree = Number(data.out_degree || 0)
    const twoHopReach = Number(data.two_hop_reach || 0)
    const turnoverRatio = Number(data.turnover_ratio || 0)

    // Build algorithm results from this account's computed graph metrics.
    const algorithm_results = [
      {
        name: "Account Risk Score",
        score: accountRisk,
        threshold: 0.5,
        status: accountRisk >= 0.5 ? "flagged" : "safe",
        timestamp: now,
        reason: "Combined heuristic score from fan-in, fan-out, activity, fund flow and centrality",
        model_type: "Graph",
        metrics: {
          fan_in: Number(data.fan_in || 0),
          fan_out: Number(data.fan_out || 0),
          in_degree: inDegree,
          out_degree: outDegree,
        },
      },
      {
        name: "PageRank Centrality",
        score: pagerank,
        threshold: 0.05,
        status: pagerank > 0.05 ? "flagged" : "safe",
        timestamp: now,
        reason: `PageRank: ${pagerank.toFixed(4)} - Importance in network flow`,
        model_type: "Graph",
        metrics: { pagerank },
      },
      {
        name: "Betweenness Centrality",
        score: betweenness,
        threshold: 0.02,
        status: betweenness > 0.02 ? "flagged" : "safe",
        timestamp: now,
        reason: `Betweenness: ${betweenness.toFixed(4)} - Bridge/connector in network`,
        model_type: "Graph",
        metrics: { betweenness },
      },
      {
        name: "Degree Analysis",
        score: Math.min(1, (inDegree + outDegree) / 50),
        threshold: 0.3,
        status: inDegree + outDegree > 15 ? "flagged" : "safe",
        timestamp: now,
        reason: `In-Degree: ${inDegree}, Out-Degree: ${outDegree} - Connection pattern`,
        model_type: "Graph",
        metrics: { in_degree: inDegree, out_degree: outDegree },
      },
      {
        name: "Two-Hop Reach Analysis",
        score: Math.min(1, twoHopReach / 200),
        threshold: 0.2,
        status: twoHopReach > 40 ? "flagged" : "safe",
        timestamp: now,
        reason: `Two-hop reach: ${twoHopReach} accounts - Network influence`,
        model_type: "Graph",
        metrics: { two_hop_reach: twoHopReach },
      },
      {
        name: "Turnover Ratio Analysis",
        score: turnoverRatio,
        threshold: 0.8,
        status: Math.abs(turnoverRatio - 1) < 0.25 ? "flagged" : "safe",
        timestamp: now,
        reason: `Turnover: ${turnoverRatio.toFixed(2)} - Fund flow pattern (near 1.0 = suspicious)`,
        model_type: "Financial",
        metrics: { turnover_ratio: turnoverRatio },
      },
    ]

    // Prefer related accounts from the graph snapshot; fall back to graph nodes.
    const graphRelated = (graphData.nodes || [])
      .filter((n: any) => n.id !== accountId)
      .slice(0, 15)
      .map((n: any) => ({
        account_id: n.id,
        account_risk: n.risk || 0,
        risk_category: n.risk_category || "LOW",
        in_degree: 0,
        out_degree: 0,
      }))
    const related_accounts =
      Array.isArray(data.related_accounts) && data.related_accounts.length > 0
        ? data.related_accounts
        : graphRelated

    return NextResponse.json({
      ...data,
      algorithm_results,
      related_accounts,
      transactions: transactions.slice(0, 50),
      graph_data: graphData,
    })
  } catch (error) {
    console.error("Failed to fetch account:", error)

    // Return a clear error message
    return NextResponse.json(
      {
        error: "Failed to load account data",
        message: error instanceof Error ? error.message : "Unknown error",
        account_id: accountId,
        hint: "Make sure the Python API is running and graph data exists. Run: uv run --active python scripts/build_graph.py --dataset paysim",
      },
      { status: 500 }
    )
  }
}
