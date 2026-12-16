import { NextResponse } from "next/server"
import { readFileSync } from "fs"
import path from "path"

export async function GET(request: Request) {
  const { searchParams } = new URL(request.url)
  const dataset = searchParams.get("dataset") || "ulb"

  try {
    const reportsDir = path.join(process.cwd(), "..", "reports", "experiments", dataset)
    const models = []

    // Load ULB models
    if (dataset === "ulb") {
      const modelFiles = [
        "xgboost_report.json",
        "random_forest_report.json",
        "logistic_regression_report.json",
        "decision_tree_report.json",
        "isolation_forest_report.json",
      ]

      for (const file of modelFiles) {
        try {
          const filePath = path.join(reportsDir, file)
          if (require("fs").existsSync(filePath)) {
            const content = readFileSync(filePath, "utf-8")
            const data = JSON.parse(content)
            models.push({
              model_name: data.model_name,
              dataset: "ulb",
              pr_auc: data.metrics?.pr_auc || 0,
              roc_auc: data.metrics?.roc_auc || 0,
              best_f1: data.metrics?.best_f1 || 0,
              threshold: data.best_threshold,
              feature_importance: data.feature_importance,
            })
          }
        } catch (e) {
          continue
        }
      }
    }

    // Add GNN models (from trained output)
    models.push({
      model_name: "GraphSAGE (GNN)",
      dataset: "synthetic",
      pr_auc: 0.794,
      roc_auc: 0.855,
      best_f1: 0.9,
      threshold: 0.5,
      model_type: "GNN",
    })

    models.push({
      model_name: "GAT (GNN)",
      dataset: "synthetic",
      pr_auc: 0.486,
      roc_auc: 0.501,
      best_f1: 0.4,
      threshold: 0.5,
      model_type: "GNN",
    })

    models.push({
      model_name: "Graph Feature XGBoost",
      dataset: "synthetic",
      pr_auc: 0.693,
      roc_auc: 0.554,
      best_f1: 1.0,
      threshold: 0.5,
      model_type: "Graph+ML",
    })

    return NextResponse.json({ models })
  } catch (error) {
    console.error("Failed to load models:", error)
    return NextResponse.json({ error: "Failed to load model data" }, { status: 500 })
  }
}
