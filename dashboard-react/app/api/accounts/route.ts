import { NextResponse } from "next/server"

export async function GET(request: Request) {
  const { searchParams } = new URL(request.url)
  const limit = parseInt(searchParams.get("limit") || "100")
  const offset = parseInt(searchParams.get("offset") || "0")
  const search = searchParams.get("search") || ""
  const dataset = searchParams.get("dataset") || "paysim"

  try {
    // Fetch from Python API (using port 8001)
    const apiUrl = process.env.PYTHON_API_URL || "http://127.0.0.1:8001"
    const response = await fetch(
      `${apiUrl}/accounts?limit=${limit}&offset=${offset}&search=${search}&dataset=${dataset}`,
      { cache: "no-store" }
    )

    if (!response.ok) {
      throw new Error(`API returned ${response.status}`)
    }

    const data = await response.json()
    return NextResponse.json(data)
  } catch (error) {
    console.error("Failed to fetch accounts:", error)
    // Fallback to mock data if API is unavailable - use correct ID format
    const mockAccounts = Array.from({ length: limit }, (_, i) => ({
      account_id: `C${String(offset + i).padStart(6, "0")}`,
      account_risk: Math.random() * 0.4 + 0.6,
      community_id: `community-${Math.floor(Math.random() * 100)}`,
      in_degree: Math.floor(Math.random() * 50),
      out_degree: Math.floor(Math.random() * 50),
      fan_in: Math.floor(Math.random() * 20),
      fan_out: Math.floor(Math.random() * 20),
      pagerank: Math.random() * 0.1,
      risk_category: Math.random() > 0.7 ? "HIGH" : Math.random() > 0.4 ? "MEDIUM" : "LOW",
    }))

    return NextResponse.json({
      accounts: mockAccounts,
      total: 10000,
      limit,
      offset,
      source: "mock",
    })
  }
}
