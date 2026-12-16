import { NextResponse } from "next/server"

export async function GET(
  request: Request,
  { params }: { params: { id: string } }
) {
  // Decode in case the route parameter is still URL-encoded.
  const accountId = decodeURIComponent(params.id)
  const { searchParams } = new URL(request.url)
  const dataset = searchParams.get("dataset") || "paysim"
  const hops = parseInt(searchParams.get("hops") || "2")

  try {
    // Fetch from Python API
    const apiUrl = process.env.PYTHON_API_URL || "http://127.0.0.1:8001"
    const response = await fetch(
      `${apiUrl}/graph/${accountId}?dataset=${dataset}&hops=${hops}`,
      { cache: "no-store" }
    )

    if (!response.ok) {
      throw new Error(`API returned ${response.status}`)
    }

    const data = await response.json()
    return NextResponse.json(data)
  } catch (error) {
    console.error("Failed to fetch graph data:", error)

    // Fallback to mock data
    const nodes = [
      { id: accountId, label: accountId, group: "central", risk: 0.92, risk_category: "HIGH", is_central: true },
    ]

    const edges = []

    for (let i = 0; i < 15; i++) {
      const nodeId = `ACC-${String(i + 200).padStart(5, "0")}`
      const isHighRisk = i % 3 === 0

      nodes.push({
        id: nodeId,
        label: nodeId,
        group: isHighRisk ? "high_risk" : "normal",
        risk: isHighRisk ? 0.85 + Math.random() * 0.1 : 0.3 + Math.random() * 0.3,
        risk_category: isHighRisk ? "HIGH" : "LOW",
        is_central: false,
      })

      edges.push({
        from: accountId,
        to: nodeId,
        amount: Math.random() * 50000,
        tx_type: "TRANSFER",
      })
    }

    return NextResponse.json({
      nodes,
      edges,
      total_nodes: nodes.length,
      total_edges: edges.length,
      source: "mock",
    })
  }
}
