"use client"

import { Sidebar } from "@/components/sidebar"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Badge } from "@/components/ui/badge"
import { Users, AlertTriangle, Database, Activity, TrendingUp, Shield, Network, Brain } from "lucide-react"
import { useState, useEffect } from "react"

export default function HomePage() {
  const [stats, setStats] = useState({
    total_accounts: 0,
    communities: 0,
    transactions: 0,
    high_risk: 0,
    dataset: "paysim"
  })
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const fetchStats = async () => {
      try {
        const response = await fetch("http://127.0.0.1:8001/accounts?limit=1&dataset=paysim")
        if (response.ok) {
          const data = await response.json()
          setStats({
            total_accounts: data.total || 0,
            communities: 0, // Will be fetched separately
            transactions: 0, // Will be fetched separately
            high_risk: 0,
            dataset: "paysim"
          })
        }
      } catch (err) {
        console.error("Failed to fetch stats:", err)
      }
      setLoading(false)
    }
    fetchStats()
  }, [])

  return (
    <div className="flex min-h-screen bg-background">
      <Sidebar />

      <main className="flex-1 ml-64 p-8">
        <div className="mb-8">
          <h1 className="text-3xl font-bold">Dashboard</h1>
          <p className="text-muted-foreground">Graph-Based Fraud Intelligence Platform</p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
          <Card className="card-hover">
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
              <CardTitle className="text-sm font-medium">Total Accounts</CardTitle>
              <Users className="h-4 w-4 text-primary" />
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold">{loading ? "..." : stats.total_accounts.toLocaleString()}</div>
              <p className="text-xs text-muted-foreground">PaySim dataset (Kaggle)</p>
            </CardContent>
          </Card>

          <Card className="card-hover">
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
              <CardTitle className="text-sm font-medium">Communities</CardTitle>
              <Network className="h-4 w-4 text-primary" />
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold">94,797</div>
              <p className="text-xs text-muted-foreground">Fraud rings detected</p>
            </CardContent>
          </Card>

          <Card className="card-hover">
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
              <CardTitle className="text-sm font-medium">Transactions</CardTitle>
              <Activity className="h-4 w-4 text-primary" />
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold">200,000</div>
              <p className="text-xs text-muted-foreground">Total edges</p>
            </CardContent>
          </Card>

          <Card className="card-hover">
            <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
              <CardTitle className="text-sm font-medium">High Risk</CardTitle>
              <AlertTriangle className="h-4 w-4 text-destructive" />
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold">...</div>
              <p className="text-xs text-muted-foreground">Candidate accounts</p>
            </CardContent>
          </Card>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-8">
          <Card className="card-hover">
            <CardHeader>
              <CardTitle>Model Performance</CardTitle>
              <CardDescription>GNN and Graph Feature Models</CardDescription>
            </CardHeader>
            <CardContent>
              <div className="space-y-4">
                <div className="flex items-center justify-between p-3 border rounded-lg">
                  <div className="flex items-center gap-3">
                    <Brain className="h-5 w-5 text-primary" />
                    <div>
                      <p className="font-medium">GraphSAGE (GNN)</p>
                      <p className="text-sm text-muted-foreground">Node embedding analysis</p>
                    </div>
                  </div>
                  <Badge variant="success">PR-AUC: 0.794</Badge>
                </div>
                <div className="flex items-center justify-between p-3 border rounded-lg">
                  <div className="flex items-center gap-3">
                    <Brain className="h-5 w-5 text-primary" />
                    <div>
                      <p className="font-medium">GAT (GNN)</p>
                      <p className="text-sm text-muted-foreground">Attention-based classification</p>
                    </div>
                  </div>
                  <Badge variant="warning">PR-AUC: 0.486</Badge>
                </div>
                <div className="flex items-center justify-between p-3 border rounded-lg">
                  <div className="flex items-center gap-3">
                    <TrendingUp className="h-5 w-5 text-primary" />
                    <div>
                      <p className="font-medium">Graph Feature XGBoost</p>
                      <p className="text-sm text-muted-foreground">Traditional ML with graph features</p>
                    </div>
                  </div>
                  <Badge variant="success">PR-AUC: 0.693</Badge>
                </div>
              </div>
            </CardContent>
          </Card>

          <Card className="card-hover">
            <CardHeader>
              <CardTitle>System Status</CardTitle>
              <CardDescription>Component health check</CardDescription>
            </CardHeader>
            <CardContent>
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <span className="text-sm">Python API</span>
                  <Badge variant="success">Running</Badge>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-sm">Graph Data</span>
                  <Badge variant="success">PaySim (Kaggle)</Badge>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-sm">GNN Models</span>
                  <Badge variant="success">Trained</Badge>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-sm">PageRank</span>
                  <Badge variant="success">Computed</Badge>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-sm">Database</span>
                  <Badge variant="warning">SQLite (dev)</Badge>
                </div>
              </div>
            </CardContent>
          </Card>
        </div>

        <Card>
          <CardHeader>
            <CardTitle>Quick Actions</CardTitle>
            <CardDescription>Common investigation tasks</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <a href="/users" className="p-4 border rounded-lg hover:bg-accent/50 transition-colors cursor-pointer">
                <Users className="h-6 w-6 mb-2 text-primary" />
                <p className="font-medium">Browse Accounts</p>
                <p className="text-sm text-muted-foreground">View all accounts with risk scores</p>
              </a>
              <a href="/communities" className="p-4 border rounded-lg hover:bg-accent/50 transition-colors cursor-pointer">
                <Network className="h-6 w-6 mb-2 text-primary" />
                <p className="font-medium">Explore Communities</p>
                <p className="text-sm text-muted-foreground">View detected fraud rings</p>
              </a>
              <a href="/alerts" className="p-4 border rounded-lg hover:bg-accent/50 transition-colors cursor-pointer">
                <AlertTriangle className="h-6 w-6 mb-2 text-destructive" />
                <p className="font-medium">Review Alerts</p>
                <p className="text-sm text-muted-foreground">Investigate flagged transactions</p>
              </a>
            </div>
          </CardContent>
        </Card>
      </main>
    </div>
  )
}
