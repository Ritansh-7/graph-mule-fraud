"use client"

import { useState, useEffect } from "react"
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card"
import { Badge } from "@/components/ui/badge"
import { Network, Users, ArrowRightLeft, Clock, DollarSign, AlertTriangle } from "lucide-react"

interface RelationshipViewerProps {
  accountId: string
}

export default function RelationshipViewer({ accountId }: RelationshipViewerProps) {
  const [relationships, setRelationships] = useState<any[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const fetchRelationships = async () => {
      try {
        const response = await fetch(`/api/graph/${accountId}?dataset=paysim&hops=1`)
        if (response.ok) {
          const data = await response.json()

          // Build relationship entities from graph data
          const rels = [
            {
              type: "Direct Transactions",
              icon: ArrowRightLeft,
              count: data.edges?.length || 0,
              description: "Immediate transaction connections",
              entities: (data.edges || []).slice(0, 5).map((e: any) => ({
                from: e.from,
                to: e.to,
                amount: e.amount,
                tx_type: e.tx_type,
              })),
            },
            {
              type: "Connected Accounts",
              icon: Users,
              count: (data.nodes?.length || 0) - 1,
              description: "All accounts in the network neighborhood",
              entities: (data.nodes || []).filter((n: any) => n.id !== accountId).slice(0, 5),
            },
            {
              type: "High-Risk Connections",
              icon: AlertTriangle,
              count: (data.nodes || []).filter((n: any) => n.risk_category === "HIGH").length,
              description: "Accounts with high risk scores",
              entities: (data.nodes || []).filter((n: any) => n.risk_category === "HIGH").slice(0, 5),
            },
            {
              type: "Community Members",
              icon: Network,
              count: (data.nodes || []).filter((n: any) => n.group === "high_risk" || n.group === "normal").length,
              description: "Accounts in the same risk group",
              entities: (data.nodes || []).slice(0, 5),
            },
          ]

          setRelationships(rels)
        } else {
          setError("Failed to load graph data")
        }
      } catch (err) {
        console.error("Failed to fetch relationships:", err)
        setError("Failed to load relationships")
      }
      setLoading(false)
    }
    fetchRelationships()
  }, [accountId])

  if (loading) {
    return <div className="text-center py-8 text-muted-foreground">Loading relationships...</div>
  }

  if (error) {
    return (
      <div className="text-center py-8 text-muted-foreground">
        <p>{error}</p>
        <p className="text-sm mt-2">The graph may be too large to load for this account.</p>
      </div>
    )
  }

  if (relationships.length === 0) {
    return <div className="text-center py-8 text-muted-foreground">No relationships found</div>
  }

  return (
    <div className="space-y-4">
      {relationships.map((rel) => {
        const Icon = rel.icon
        return (
          <Card key={rel.type} className="card-hover">
            <CardHeader className="pb-3">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Icon className="h-5 w-5 text-primary" />
                  <CardTitle className="text-base">{rel.type}</CardTitle>
                </div>
                <Badge variant="outline">{rel.count}</Badge>
              </div>
              <CardDescription className="text-xs">{rel.description}</CardDescription>
            </CardHeader>
            <CardContent>
              <div className="space-y-2">
                {rel.entities.slice(0, 3).map((entity: any, i: number) => (
                  <div key={i} className="flex items-center justify-between p-2 bg-muted/50 rounded text-sm">
                    <span className="font-mono">{entity.from || entity.id}</span>
                    {entity.to && <ArrowRightLeft className="h-3 w-3 mx-2 text-muted-foreground" />}
                    {entity.to && <span className="font-mono">{entity.to}</span>}
                    {entity.amount && (
                      <span className="text-muted-foreground">${entity.amount.toFixed(0)}</span>
                    )}
                    {entity.risk_category && (
                      <Badge
                        variant={
                          entity.risk_category === "HIGH"
                            ? "destructive"
                            : entity.risk_category === "MEDIUM"
                            ? "warning"
                            : "success"
                        }
                        className="text-xs"
                      >
                        {entity.risk_category}
                      </Badge>
                    )}
                  </div>
                ))}
                {rel.entities.length > 3 && (
                  <div className="text-xs text-muted-foreground text-center pt-2">
                    +{rel.entities.length - 3} more
                  </div>
                )}
              </div>
            </CardContent>
          </Card>
        )
      })}
    </div>
  )
}
