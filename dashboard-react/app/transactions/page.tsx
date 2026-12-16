"use client"

import { useState, useEffect } from "react"
import { Sidebar } from "@/components/sidebar"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Badge } from "@/components/ui/badge"
import { Input } from "@/components/ui/input"
import { Activity, Search } from "lucide-react"

export default function TransactionsPage() {
  const [transactions, setTransactions] = useState<any[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const fetchTransactions = async () => {
      try {
        const response = await fetch("http://127.0.0.1:8001/transactions?limit=100")
        if (response.ok) {
          const data = await response.json()
          setTransactions(data)
        } else {
          console.error("API returned non-OK status:", response.status)
        }
      } catch (err) {
        console.error("Failed to fetch transactions:", err)
      }
      setLoading(false)
    }
    fetchTransactions()
  }, [])

  return (
    <div className="flex min-h-screen bg-background">
      <Sidebar />

      <main className="flex-1 ml-64 p-8">
        <div className="mb-8">
          <h1 className="text-3xl font-bold">Transactions</h1>
          <p className="text-muted-foreground">Recent scored transactions</p>
        </div>

        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <CardTitle>Transaction History</CardTitle>
              <div className="relative">
                <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 h-4 w-4 text-muted-foreground" />
                <Input placeholder="Search transactions..." className="pl-10 w-64" />
              </div>
            </div>
          </CardHeader>
          <CardContent>
            {loading ? (
              <div className="text-center py-8 text-muted-foreground">Loading transactions...</div>
            ) : transactions.length === 0 ? (
              <div className="text-center py-8 text-muted-foreground">
                <Activity className="h-12 w-12 mx-auto mb-4 opacity-50" />
                <p>No transactions found. Start the Python API to load transactions.</p>
              </div>
            ) : (
              <div className="space-y-2 max-h-[600px] overflow-auto">
                {transactions.map((tx) => (
                  <div key={tx.transaction_id} className="flex items-center justify-between p-3 border rounded-lg hover:bg-accent/50 transition-colors">
                    <div className="flex items-center gap-4">
                      <div className="font-mono text-sm">{tx.transaction_id}</div>
                      <div className="text-sm">
                        {tx.source_account} → {tx.dest_account}
                      </div>
                      <Badge variant="outline">{tx.tx_type}</Badge>
                    </div>
                    <div className="flex items-center gap-4">
                      <span className="font-medium">${tx.amount?.toFixed(2) || "0.00"}</span>
                      <Badge variant={tx.risk_category === "HIGH" ? "destructive" : "outline"}>
                        {tx.risk_category || "UNKNOWN"}
                      </Badge>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </main>
    </div>
  )
}
