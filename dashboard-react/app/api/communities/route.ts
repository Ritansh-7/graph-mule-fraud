import { NextResponse } from "next/server"
import { readFileSync } from "fs"
import path from "path"

export async function GET(request: Request) {
  const { searchParams } = new URL(request.url)
  const dataset = searchParams.get("dataset") || "paysim"

  try {
    // Read community risk JSON directly from file
    const dataDir = path.join(process.cwd(), "..", "data", "processed", dataset, "graph", "snapshots")
    const snapshots = [
      "14",  // PaySim cutoff
      "768",
      "720"
    ] // Known snapshot directories

    let communityData = []

    for (const snapshot of snapshots) {
      const filePath = path.join(dataDir, snapshot, "community_risk.json")
      try {
        if (require("fs").existsSync(filePath)) {
          const fileContent = readFileSync(filePath, "utf-8")
          communityData = JSON.parse(fileContent)
          break
        }
      } catch (e) {
        continue
      }
    }

    if (communityData.length === 0) {
      return NextResponse.json(
        { error: "No community data found", hint: "Run: uv run --active python scripts/build_graph.py --dataset synthetic" },
        { status: 404 }
      )
    }

    return NextResponse.json(communityData)
  } catch (error) {
    console.error("Failed to load communities:", error)
    return NextResponse.json(
      { error: "Failed to load community data" },
      { status: 500 }
    )
  }
}
