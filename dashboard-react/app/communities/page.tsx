"use client"

import { useState, useEffect } from "react"
import { Sidebar } from "@/components/sidebar"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Database, Network, ChevronLeft, ChevronRight } from "lucide-react"

export default function CommunitiesPage() {
  const [communities, setCommunities] = useState<any[]>([])
  const [loading, setLoading] = useState(true)
  const [total, setTotal] = useState(0)
  const [offset, setOffset] = useState(0)
  const limit = 50  // Load 50 communities per page for better performance

  useEffect(() => {
    const fetchCommunities = async () => {
      setLoading(true)
      try {
        // Use Next.js API proxy (configured to port 8001)
        const response = await fetch(`/api/fraud-rings?dataset=paysim&limit=${limit}&offset=${offset}`)
        if (response.ok) {
          const data = await response.json()
          // Handle both old array format and new paginated format
          if (Array.isArray(data)) {
            setCommunities(data)
            setTotal(data.length)
          } else if (data.communities) {
            setCommunities(data.communities)
            setTotal(data.total)
          }
        }
      } catch (err) {
        console.error("Failed to fetch communities:", err)
      }
      setLoading(false)
    }
    fetchCommunities()
  }, [offset])

  const handleNextPage = () => {
    if (offset + limit < total) {
      setOffset(offset + limit)
    }
  }

  const handlePrevPage = () => {
    if (offset > 0) {
      setOffset(offset - limit)
    }
  }

  return (
    <div className="flex min-h-screen bg-background">
      <Sidebar />

      <main className="flex-1 ml-64 p-8">
        <div className="mb-8">
          <h1 className="text-3xl font-bold">Communities</h1>
          <p className="text-muted-foreground">Detected fraud rings and account communities</p>
        </div>

        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <CardTitle>Fraud Rings</CardTitle>
              <div className="flex items-center gap-4">
                <Badge variant="outline">{total} total communities</Badge>
                <Badge variant="secondary">{Math.min(offset + limit, total)} shown</Badge>
              </div>
            </div>
          </CardHeader>
          <CardContent>
            {loading ? (
              <div className="text-center py-8 text-muted-foreground">Loading communities...</div>
            ) : communities.length === 0 ? (
              <div className="text-center py-8 text-muted-foreground">
                <Database className="h-12 w-12 mx-auto mb-4 opacity-50" />
                <p>No communities found. Build graph data first.</p>
                <p className="text-sm mt-2">Run: uv run --active python scripts/build_graph.py --dataset paysim</p>
              </div>
            ) : (
              <>
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                  {communities.map((comm) => (
                    <Card key={comm.community_id} className="hover:bg-accent/50 transition-colors cursor-pointer">
                      <CardHeader className="pb-3">
                        <div className="flex items-center justify-between mb-2">
                          <Network className="h-5 w-5 text-primary" />
                          <Badge variant={comm.risk_score > 0.5 ? "destructive" : comm.risk_score > 0.3 ? "warning" : "success"}>
                            {(comm.risk_score * 100).toFixed(0)}% Risk
                          </Badge>
                        </div>
                        <CardTitle className="text-base">{comm.community_id}</CardTitle>
                      </CardHeader>
                      <CardContent>
                        <div className="space-y-2">
                          <div className="flex justify-between text-sm">
                            <span className="text-muted-foreground">Size</span>
                            <span className="font-medium">{comm.size} accounts</span>
                          </div>
                          <div className="flex flex-wrap gap-1">
                            {comm.reason_codes?.map((code: string) => (
                              <Badge key={code} variant="outline" className="text-xs">
                                {code}
                              </Badge>
                            ))}
                          </div>
                        </div>
                      </CardContent>
                    </Card>
                  ))}
                </div>

                {/* Pagination Controls */}
                {total > limit && (
                  <div className="flex items-center justify-between mt-6 pt-6 border-t">
                    <Button
                      variant="outline"
                      onClick={handlePrevPage}
                      disabled={offset === 0}
                    >
                      <ChevronLeft className="h-4 w-4 mr-2" />
                      Previous
                    </Button>
                    <span className="text-sm text-muted-foreground">
                      Page {Math.floor(offset / limit) + 1} of {Math.ceil(total / limit)}
                    </span>
                    <Button
                      variant="outline"
                      onClick={handleNextPage}
                      disabled={offset + limit >= total}
                    >
                      Next
                      <ChevronRight className="h-4 w-4 ml-2" />
                    </Button>
                  </div>
                )}
              </>
            )}
          </CardContent>
        </Card>
      </main>
    </div>
  )
}
