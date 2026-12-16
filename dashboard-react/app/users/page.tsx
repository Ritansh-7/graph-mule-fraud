"use client"

import { useState, useEffect } from "react"
import { Sidebar } from "@/components/sidebar"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Search, ArrowUpDown, Eye, ChevronLeft, ChevronRight } from "lucide-react"
import Link from "next/link"

export default function UsersPage() {
  const [searchQuery, setSearchQuery] = useState("")
  const [debouncedQuery, setDebouncedQuery] = useState("")
  const [sortField, setSortField] = useState<"account_risk" | "in_degree" | "out_degree">("account_risk")
  const [sortOrder, setSortOrder] = useState<"asc" | "desc">("desc")
  const [accounts, setAccounts] = useState<any[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [offset, setOffset] = useState(0)
  const limit = 25  // Reduced to 25 for faster loading

  // Debounce search input
  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedQuery(searchQuery)
    }, 500)
    return () => clearTimeout(timer)
  }, [searchQuery])

  const fetchAccounts = async (newOffset: number = 0) => {
    setLoading(true)
    try {
      const response = await fetch(
        `/api/accounts?limit=${limit}&offset=${newOffset}&search=${debouncedQuery}`
      )
      const data = await response.json()
      setAccounts(data.accounts || [])
      setTotal(data.total || 0)
      setLoading(false)
    } catch (err) {
      console.error("Failed to fetch accounts:", err)
      setLoading(false)
    }
  }

  useEffect(() => {
    setOffset(0)
    fetchAccounts(0)
  }, [debouncedQuery])

  const handleSort = (field: typeof sortField) => {
    if (sortField === field) {
      setSortOrder(sortOrder === "asc" ? "desc" : "asc")
    } else {
      setSortField(field)
      setSortOrder("desc")
    }
    // Sort client-side for current page
    const sorted = [...accounts].sort((a, b) => {
      const aVal = a[sortField] as number
      const bVal = b[sortField] as number
      return sortOrder === "asc" ? aVal - bVal : bVal - aVal
    })
    setAccounts(sorted)
  }

  const handleNextPage = () => {
    if (offset + limit < total) {
      setOffset(offset + limit)
      fetchAccounts(offset + limit)
    }
  }

  const handlePrevPage = () => {
    if (offset > 0) {
      setOffset(offset - limit)
      fetchAccounts(offset - limit)
    }
  }

  if (loading) {
    return (
      <div className="flex min-h-screen bg-background">
        <Sidebar />
        <main className="flex-1 ml-64 p-8">
          <div className="flex items-center justify-center h-96">
            <div className="text-muted-foreground">Loading accounts...</div>
          </div>
        </main>
      </div>
    )
  }

  return (
    <div className="flex min-h-screen bg-background">
      <Sidebar />

      <main className="flex-1 ml-64 p-8">
        <div className="mb-8">
          <h1 className="text-3xl font-bold">Accounts</h1>
          <p className="text-muted-foreground">Browse and investigate all accounts</p>
        </div>

        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <CardTitle>Account List</CardTitle>
              <div className="flex items-center gap-4">
                <div className="relative">
                  <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 h-4 w-4 text-muted-foreground" />
                  <Input
                    placeholder="Search accounts..."
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    className="pl-10 w-64"
                  />
                </div>
              </div>
            </div>
          </CardHeader>
          <CardContent>
            <div className="mb-4 flex items-center justify-between">
              <div className="flex items-center gap-2 text-sm text-muted-foreground">
                <span>{total.toLocaleString()} total accounts</span>
                <span>•</span>
                <span>Showing {Math.min(offset + limit, total)} of {total}</span>
              </div>
              <div className="flex items-center gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={handlePrevPage}
                  disabled={offset === 0}
                >
                  <ChevronLeft className="h-4 w-4" />
                  Previous
                </Button>
                <span className="text-sm text-muted-foreground">
                  Page {Math.floor(offset / limit) + 1} of {Math.ceil(total / limit)}
                </span>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={handleNextPage}
                  disabled={offset + limit >= total}
                >
                  Next
                  <ChevronRight className="h-4 w-4" />
                </Button>
              </div>
            </div>

            <div className="border rounded-lg overflow-hidden">
              <div className="max-h-[calc(100vh-400px)] overflow-auto">
                {accounts.map((account) => (
                  <div key={account.account_id} className="flex items-center justify-between p-4 border-b hover:bg-accent/50 transition-colors">
                    <div className="flex items-center gap-4">
                      <div className="font-mono text-sm">{account.account_id}</div>
                      <Badge
                        variant={
                          account.risk_category === "HIGH"
                            ? "destructive"
                            : account.risk_category === "MEDIUM"
                            ? "warning"
                            : "success"
                        }
                      >
                        {account.risk_category}
                      </Badge>
                      <span className="text-sm text-muted-foreground">
                        Risk: {((account.account_risk || 0) * 100).toFixed(1)}%
                      </span>
                    </div>

                    <div className="flex items-center gap-6 text-sm text-muted-foreground">
                      <div className="flex items-center gap-2 cursor-pointer hover:text-foreground" onClick={() => handleSort("in_degree")}>
                        <span>In-Deg: {account.in_degree || 0}</span>
                        <ArrowUpDown className="h-3 w-3" />
                      </div>
                      <div className="flex items-center gap-2 cursor-pointer hover:text-foreground" onClick={() => handleSort("out_degree")}>
                        <span>Out-Deg: {account.out_degree || 0}</span>
                        <ArrowUpDown className="h-3 w-3" />
                      </div>
                      <div>PageRank: {(account.pagerank || 0).toFixed(4)}</div>
                      <Link href={`/users/${account.account_id}`}>
                        <Button size="sm" variant="outline">
                          <Eye className="h-4 w-4 mr-2" />
                          View
                        </Button>
                      </Link>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </CardContent>
        </Card>
      </main>
    </div>
  )
}
