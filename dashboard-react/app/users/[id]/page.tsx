"use client"

import { useState, useEffect } from "react"
import { useParams } from "next/navigation"
import { Sidebar } from "@/components/sidebar"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { ArrowLeft, TrendingUp, AlertTriangle, Shield, Network, FileText, Activity } from "lucide-react"
import Link from "next/link"
import dynamic from "next/dynamic"

// Lazy load graph components for performance
const CanonicalGraph = dynamic(() => import("@/components/canonical-graph"), {
  loading: () => <div className="h-96 flex items-center justify-center text-muted-foreground">Loading graph...</div>,
  ssr: false,
})

const Neo4jGraph = dynamic(() => import("@/components/neo4j-graph"), {
  loading: () => <div className="h-96 flex items-center justify-center text-muted-foreground">Loading Neo4j graph...</div>,
  ssr: false,
})

const RelationshipViewer = dynamic(() => import("@/components/relationship-viewer"), {
  loading: () => <div className="h-96 flex items-center justify-center text-muted-foreground">Loading relationships...</div>,
  ssr: false,
})

// Remove mock data - will fetch from API


export default function UserProfilePage() {
  const params = useParams()
  // Account IDs contain ":" (for example acct:C123). Next.js can leave the
  // value URL-encoded, so decode it before using it in API calls.
  const rawAccountId = params.id as string
  const accountId = decodeURIComponent(rawAccountId)

  const [selectedTab, setSelectedTab] = useState("overview")
  const [accountData, setAccountData] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [algorithmResults, setAlgorithmResults] = useState<any[]>([])
  const [transactions, setTransactions] = useState<any[]>([])

  useEffect(() => {
    const fetchAccountData = async () => {
      try {
        const [response, graphResponse] = await Promise.all([
          fetch(`/api/accounts/${encodeURIComponent(accountId)}`),
          fetch(`/api/graph/${encodeURIComponent(accountId)}?dataset=paysim&hops=1`),
        ])
        const data = await response.json()

        if (!response.ok) {
          throw new Error(data.message || data.error || "Failed to fetch account data")
        }

        setAccountData(data)
        setAlgorithmResults(data.algorithm_results || [])

        // Build the transaction list from the graph edges
        const graph = graphResponse.ok ? await graphResponse.json() : { edges: [] }
        const edges = graph.edges || []
        setTransactions(
          edges.map((e: any, i: number) => ({
            transaction_id: `TXN-${i}`,
            source_account: e.from,
            dest_account: e.to,
            amount: e.amount,
            tx_type: e.tx_type || "TRANSFER",
            event_time: new Date().toISOString(),
            status: "COMPLETED",
            label_fraud: false,
          }))
        )
        setLoading(false)
      } catch (err) {
        console.error("Failed to fetch account:", err)
        setError(err instanceof Error ? err.message : "Failed to load account data")
        setLoading(false)
      }
    }

    fetchAccountData()
  }, [accountId])

  if (loading) {
    return (
      <div className="flex min-h-screen bg-background">
        <Sidebar />
        <main className="flex-1 ml-64 p-8">
          <div className="flex items-center justify-center h-96">
            <div className="text-muted-foreground">Loading account data...</div>
          </div>
        </main>
      </div>
    )
  }

  if (error || !accountData) {
    return (
      <div className="flex min-h-screen bg-background">
        <Sidebar />
        <main className="flex-1 ml-64 p-8">
          <div className="flex flex-col items-center justify-center h-96 space-y-4">
            <div className="text-destructive text-xl">{error || "Account not found"}</div>
            {error && (
              <div className="text-sm text-muted-foreground max-w-md text-center">
                Make sure the Python API is running on port 8001 and graph data exists.
                <br />
                Run: <code className="bg-muted px-2 py-1 rounded">uv run --active python scripts/build_graph.py --dataset synthetic</code>
              </div>
            )}
            <Link href="/users">
              <Button>Back to Accounts</Button>
            </Link>
          </div>
        </main>
      </div>
    )
  }

  const mockAccount = accountData
  const mockRelatedAccounts = accountData.related_accounts || []

  return (
    <div className="flex min-h-screen bg-background">
      <Sidebar />

      <main className="flex-1 ml-64 p-8">
        <div className="mb-6">
          <Link href="/users">
            <Button variant="ghost" size="sm" className="mb-4">
              <ArrowLeft className="h-4 w-4 mr-2" />
              Back to Accounts
            </Button>
          </Link>
          <div className="flex items-center justify-between">
            <div>
              <h1 className="text-3xl font-bold">{accountId}</h1>
              <p className="text-muted-foreground">Account investigation profile</p>
            </div>
            <div className="flex items-center gap-3">
              <Badge
                variant={mockAccount.risk_category === "HIGH" ? "destructive" : mockAccount.risk_category === "MEDIUM" ? "warning" : "success"}
                className="text-lg px-4 py-2"
              >
                {mockAccount.risk_category} RISK
              </Badge>
              <Button>Export Report</Button>
              <Button variant="outline">Block Account</Button>
            </div>
          </div>
        </div>

        <Tabs value={selectedTab} onValueChange={setSelectedTab} className="space-y-6">
          <TabsList className="grid w-full grid-cols-7">
            <TabsTrigger value="overview">Overview</TabsTrigger>
            <TabsTrigger value="relationships">Relationships</TabsTrigger>
            <TabsTrigger value="algorithms">Algorithms</TabsTrigger>
            <TabsTrigger value="canonical">Canonical Graph</TabsTrigger>
            <TabsTrigger value="neo4j">Neo4j Graph</TabsTrigger>
            <TabsTrigger value="transactions">Transactions</TabsTrigger>
            <TabsTrigger value="timeline">Timeline</TabsTrigger>
          </TabsList>

          <TabsContent value="relationships" className="space-y-6">
            <Card>
              <CardHeader>
                <CardTitle>Relationship Entities</CardTitle>
                <CardDescription>All connected entities and their relationships</CardDescription>
              </CardHeader>
              <CardContent>
                <RelationshipViewer accountId={accountId} />
              </CardContent>
            </Card>
          </TabsContent>

          <TabsContent value="overview" className="space-y-6">
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="text-sm font-medium">Risk Score</CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="text-2xl font-bold">{(mockAccount.account_risk * 100).toFixed(1)}%</div>
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="text-sm font-medium">In-Degree</CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="text-2xl font-bold">{mockAccount.in_degree}</div>
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="text-sm font-medium">Out-Degree</CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="text-2xl font-bold">{mockAccount.out_degree}</div>
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="text-sm font-medium">PageRank</CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="text-2xl font-bold">{mockAccount.pagerank.toFixed(4)}</div>
                </CardContent>
              </Card>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <Card>
                <CardHeader>
                  <CardTitle>Financial Metrics</CardTitle>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Total Inflow</span>
                    <span className="font-medium">${mockAccount.in_amount.toLocaleString()}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Total Outflow</span>
                    <span className="font-medium">${mockAccount.out_amount.toLocaleString()}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Turnover Ratio</span>
                    <span className="font-medium">{mockAccount.turnover_ratio.toFixed(2)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Two-Hop Reach</span>
                    <span className="font-medium">{mockAccount.two_hop_reach} accounts</span>
                  </div>
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>Reason Codes</CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="flex flex-wrap gap-2">
                    {mockAccount.reason_codes.map((code) => (
                      <Badge key={code} variant="outline">
                        {code}
                      </Badge>
                    ))}
                  </div>
                </CardContent>
              </Card>
            </div>

            <Card>
              <CardHeader>
                <CardTitle>Related Accounts</CardTitle>
                <CardDescription>Accounts with direct transactions</CardDescription>
              </CardHeader>
              <CardContent>
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                  {mockRelatedAccounts.map((acc) => (
                    <Link key={acc.account_id} href={`/users/${encodeURIComponent(acc.account_id)}`}>
                      <div className="p-4 border rounded-lg hover:bg-accent/50 transition-colors cursor-pointer">
                        <div className="flex items-center justify-between mb-2">
                          <span className="font-mono text-sm">{acc.account_id}</span>
                          <Badge
                            variant={acc.risk_category === "HIGH" ? "destructive" : acc.risk_category === "MEDIUM" ? "warning" : "success"}
                          >
                            {acc.risk_category}
                          </Badge>
                        </div>
                        <div className="text-sm text-muted-foreground">
                          In: {acc.in_degree} | Out: {acc.out_degree}
                        </div>
                      </div>
                    </Link>
                  ))}
                </div>
              </CardContent>
            </Card>
          </TabsContent>

          <TabsContent value="algorithms" className="space-y-4">
            {algorithmResults.length === 0 ? (
              <Card>
                <CardContent className="flex items-center justify-center h-96">
                  <div className="text-center">
                    <p className="text-muted-foreground">Loading algorithm results...</p>
                  </div>
                </CardContent>
              </Card>
            ) : (
              algorithmResults.map((result) => (
                <Card key={result.name}>
                  <CardHeader>
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-3">
                        {result.status === "flagged" ? (
                          <AlertTriangle className="h-5 w-5 text-destructive" />
                        ) : (
                          <Shield className="h-5 w-5 text-green-600" />
                        )}
                        <div>
                          <CardTitle className="text-lg">{result.name}</CardTitle>
                          {result.model_type && (
                            <Badge variant="outline" className="mt-1 text-xs">
                              {result.model_type}
                            </Badge>
                          )}
                        </div>
                      </div>
                      <Badge variant={result.status === "flagged" ? "destructive" : "success"}>
                        {result.status.toUpperCase()}
                      </Badge>
                    </div>
                    <CardDescription>{result.reason}</CardDescription>
                  </CardHeader>
                  <CardContent>
                    <div className="grid grid-cols-3 gap-4">
                      <div>
                        <p className="text-sm text-muted-foreground">Score</p>
                        <p className="text-lg font-bold">{(result.score * 100).toFixed(1)}%</p>
                      </div>
                      <div>
                        <p className="text-sm text-muted-foreground">Threshold</p>
                        <p className="text-lg font-bold">{(result.threshold * 100).toFixed(1)}%</p>
                      </div>
                      <div>
                        <p className="text-sm text-muted-foreground">Timestamp</p>
                        <p className="text-lg font-bold">{new Date(result.timestamp * 1000).toLocaleString()}</p>
                      </div>
                    </div>
                    {result.metrics && (
                      <div className="mt-4 pt-4 border-t">
                        <p className="text-sm font-medium mb-2">Model Metrics</p>
                        <div className="flex gap-4 text-sm">
                          {Object.entries(result.metrics).map(([key, value]) => (
                            <div key={key}>
                              <span className="text-muted-foreground">{key}:</span>{" "}
                              <span className="font-medium">{typeof value === "number" ? value.toFixed(3) : value}</span>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </CardContent>
                </Card>
              ))
            )}
          </TabsContent>

          <TabsContent value="canonical">
            <Card>
              <CardHeader>
                <CardTitle>Canonical Network Graph</CardTitle>
                <CardDescription>Account transaction network from canonical data</CardDescription>
              </CardHeader>
              <CardContent>
                <CanonicalGraph accountId={accountId} />
              </CardContent>
            </Card>
          </TabsContent>

          <TabsContent value="neo4j">
            <Card>
              <CardHeader>
                <CardTitle>Neo4j Graph Visualization</CardTitle>
                <CardDescription>Live graph from Neo4j database</CardDescription>
              </CardHeader>
              <CardContent>
                <Neo4jGraph accountId={accountId} />
              </CardContent>
            </Card>
          </TabsContent>

          <TabsContent value="transactions">
            <Card>
              <CardHeader>
                <CardTitle>Transaction History</CardTitle>
                <CardDescription>Recent transactions involving this account</CardDescription>
              </CardHeader>
              <CardContent>
                {transactions.length === 0 ? (
                  <div className="text-center py-8 text-muted-foreground">
                    No transactions found for this account.
                  </div>
                ) : (
                  <div className="space-y-2 max-h-[600px] overflow-auto">
                    {transactions.map((tx) => (
                      <div key={tx.transaction_id} className="flex items-center justify-between p-3 border rounded-lg">
                        <div className="flex items-center gap-4">
                          <div className="font-mono text-sm">{tx.transaction_id}</div>
                          <div className="text-sm">
                            {tx.source_account} → {tx.dest_account}
                          </div>
                          <Badge variant="outline">{tx.tx_type}</Badge>
                          <Badge variant="success">{tx.status}</Badge>
                        </div>
                        <div className="flex items-center gap-4">
                          <span className="font-medium">${tx.amount.toFixed(2)}</span>
                          {tx.label_fraud && <Badge variant="destructive">Fraud</Badge>}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          </TabsContent>

          <TabsContent value="timeline">
            <Card>
              <CardHeader>
                <CardTitle>Investigation Timeline</CardTitle>
                <CardDescription>Chronological events and alerts</CardDescription>
              </CardHeader>
              <CardContent>
                <div className="space-y-4">
                  {[
                    { time: "2026-12-14 17:00", event: "Assigned to L2 Review", type: "status" },
                    { time: "2026-12-14 16:30", event: "Evidence collected: 24 adverse media hits", type: "evidence" },
                    { time: "2026-12-14 16:00", event: "Community detection: Whitford mule ring surfaced", type: "analysis" },
                    { time: "2026-12-14 15:30", event: "Initial analysis: 14 linked accounts identified", type: "analysis" },
                    { time: "2026-12-14 15:00", event: "Case created: CASE-2026-0412", type: "case" },
                    { time: "2026-12-14 14:30", event: "Alert triggered: High fan-in detected", type: "alert" },
                  ].map((item, i) => (
                    <div key={i} className="flex gap-4">
                      <div className="flex flex-col items-center">
                        <div className={`w-3 h-3 rounded-full ${
                          item.type === "alert" ? "bg-destructive" :
                          item.type === "case" ? "bg-primary" :
                          item.type === "analysis" ? "bg-blue-500" :
                          item.type === "evidence" ? "bg-orange-500" :
                          "bg-green-500"
                        }`} />
                        {i < 5 && <div className="w-0.5 h-full bg-border" />}
                      </div>
                      <div className="flex-1 pb-4">
                        <div className="text-sm text-muted-foreground">{item.time}</div>
                        <div className="font-medium">{item.event}</div>
                      </div>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          </TabsContent>
        </Tabs>
      </main>
    </div>
  )
}
