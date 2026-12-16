"use client"

import { useState, useEffect } from "react"
import { Sidebar } from "@/components/sidebar"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Badge } from "@/components/ui/badge"
import { Brain, TrendingUp, BarChart3, Activity, Network } from "lucide-react"

export default function ModelsPage() {
  const [models, setModels] = useState<any[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const fetchModels = async () => {
      try {
        const response = await fetch("/api/models")
        if (response.ok) {
          const data = await response.json()
          setModels(data.models)
        }
      } catch (err) {
        console.error("Failed to fetch models:", err)
      }
      setLoading(false)
    }
    fetchModels()
  }, [])

  const getModelIcon = (modelType: string) => {
    if (modelType === "GNN") return Brain
    if (modelType === "Graph+ML") return Network
    if (modelType === "Graph") return Activity
    return TrendingUp
  }

  const getModelColor = (modelType: string) => {
    if (modelType === "GNN") return "destructive"
    if (modelType === "Graph+ML") return "warning"
    if (modelType === "Graph") return "success"
    return "outline"
  }

  return (
    <div className="flex min-h-screen bg-background">
      <Sidebar />

      <main className="flex-1 ml-64 p-8">
        <div className="mb-8">
          <h1 className="text-3xl font-bold">Models</h1>
          <p className="text-muted-foreground">ML and GNN model performance metrics</p>
        </div>

        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <CardTitle>Model Performance</CardTitle>
              <Badge variant="outline">{models.length} models</Badge>
            </div>
          </CardHeader>
          <CardContent>
            {loading ? (
              <div className="text-center py-8 text-muted-foreground">Loading models...</div>
            ) : models.length === 0 ? (
              <div className="text-center py-8 text-muted-foreground">
                <Brain className="h-12 w-12 mx-auto mb-4 opacity-50" />
                <p>No models found. Train models first.</p>
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                {models.map((model) => {
                  const Icon = getModelIcon(model.model_type)
                  return (
                    <Card key={model.model_name} className="card-hover">
                      <CardHeader className="pb-3">
                        <div className="flex items-center justify-between mb-2">
                          <Icon className="h-5 w-5 text-primary" />
                          <Badge variant={getModelColor(model.model_type)} className="text-xs">
                            {model.model_type}
                          </Badge>
                        </div>
                        <CardTitle className="text-base">{model.model_name}</CardTitle>
                        <p className="text-xs text-muted-foreground">{model.dataset}</p>
                      </CardHeader>
                      <CardContent>
                        <div className="space-y-2">
                          <div className="flex justify-between text-sm">
                            <span className="text-muted-foreground">PR-AUC</span>
                            <span className="font-medium">{(model.pr_auc * 100).toFixed(1)}%</span>
                          </div>
                          <div className="flex justify-between text-sm">
                            <span className="text-muted-foreground">ROC-AUC</span>
                            <span className="font-medium">{(model.roc_auc * 100).toFixed(1)}%</span>
                          </div>
                          <div className="flex justify-between text-sm">
                            <span className="text-muted-foreground">Best F1</span>
                            <span className="font-medium">{(model.best_f1 * 100).toFixed(1)}%</span>
                          </div>
                          <div className="flex justify-between text-sm">
                            <span className="text-muted-foreground">Threshold</span>
                            <span className="font-medium">{model.threshold?.toFixed(3) || "N/A"}</span>
                          </div>
                        </div>
                      </CardContent>
                    </Card>
                  )
                })}
              </div>
            )}
          </CardContent>
        </Card>

        <div className="mt-8 grid grid-cols-1 lg:grid-cols-2 gap-6">
          <Card>
            <CardHeader>
              <CardTitle>Model Categories</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="space-y-4">
                <div className="flex items-center justify-between p-3 border rounded-lg">
                  <div className="flex items-center gap-3">
                    <Brain className="h-5 w-5 text-destructive" />
                    <span className="font-medium">GNN Models</span>
                  </div>
                  <Badge variant="destructive">{models.filter((m) => m.model_type === "GNN").length}</Badge>
                </div>
                <div className="flex items-center justify-between p-3 border rounded-lg">
                  <div className="flex items-center gap-3">
                    <TrendingUp className="h-5 w-5 text-primary" />
                    <span className="font-medium">ML Models</span>
                  </div>
                  <Badge variant="success">{models.filter((m) => m.model_type === "ML").length}</Badge>
                </div>
                <div className="flex items-center justify-between p-3 border rounded-lg">
                  <div className="flex items-center gap-3">
                    <Activity className="h-5 w-5 text-success" />
                    <span className="font-medium">Graph Algorithms</span>
                  </div>
                  <Badge variant="success">{models.filter((m) => m.model_type === "Graph").length}</Badge>
                </div>
                <div className="flex items-center justify-between p-3 border rounded-lg">
                  <div className="flex items-center gap-3">
                    <BarChart3 className="h-5 w-5 text-warning" />
                    <span className="font-medium">Graph + ML Hybrid</span>
                  </div>
                  <Badge variant="warning">{models.filter((m) => m.model_type === "Graph+ML").length}</Badge>
                </div>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Best Performing Models</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="space-y-3">
                {models
                  .sort((a, b) => b.pr_auc - a.pr_auc)
                  .slice(0, 5)
                  .map((model, i) => (
                    <div key={model.model_name} className="flex items-center justify-between p-3 border rounded-lg">
                      <div className="flex items-center gap-3">
                        <span className="text-muted-foreground">#{i + 1}</span>
                        <span className="font-medium">{model.model_name}</span>
                      </div>
                      <Badge variant="success">{(model.pr_auc * 100).toFixed(1)}% PR-AUC</Badge>
                    </div>
                  ))}
              </div>
            </CardContent>
          </Card>
        </div>
      </main>
    </div>
  )
}
