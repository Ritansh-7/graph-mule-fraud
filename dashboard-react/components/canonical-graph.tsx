"use client"

import { useEffect, useState } from "react"
import ReactFlow, {
  Node,
  Edge,
  Background,
  Controls,
  useNodesState,
  useEdgesState,
  BackgroundVariant,
} from "reactflow"
import "reactflow/dist/style.css"

interface CanonicalGraphProps {
  accountId: string
}

export default function CanonicalGraph({ accountId }: CanonicalGraphProps) {
  const [nodes, setNodes, onNodesChange] = useNodesState([])
  const [edges, setEdges, onEdgesChange] = useEdgesState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const fetchGraph = async () => {
      try {
        // Use hops=1 for faster loading with large datasets
        const response = await fetch(`/api/graph/${accountId}?dataset=paysim&hops=1`)
        if (!response.ok) {
          throw new Error(`API returned ${response.status}`)
        }
        const data = await response.json()

        const newNodes: Node[] = []
        const newEdges: Edge[] = []

        // Central node (the account being investigated)
        newNodes.push({
          id: accountId,
          position: { x: 400, y: 300 },
          data: { label: accountId },
          style: {
            background: "#00d685",
            color: "#fff",
            border: "3px solid #fff",
            borderRadius: "50%",
            width: 80,
            height: 80,
            fontSize: 12,
          },
        })

        // Separate incoming and outgoing transactions
        const incomingEdges = (data.edges || []).filter((e: any) => e.to === accountId)
        const outgoingEdges = (data.edges || []).filter((e: any) => e.from === accountId)

        // Limit to top 20 edges each for performance
        const topIncoming = incomingEdges.slice(0, 20)
        const topOutgoing = outgoingEdges.slice(0, 20)

        // Incoming nodes (left side)
        topIncoming.forEach((edge: any, i: number) => {
          const nodeId = edge.from
          const angle = (Math.PI / 2) + (Math.PI / (topIncoming.length + 1)) * (i + 1)
          const radius = 200
          const x = 400 + radius * Math.cos(angle)
          const y = 300 + radius * Math.sin(angle)

          newNodes.push({
            id: nodeId,
            position: { x, y },
            data: { label: nodeId },
            style: {
              background: "#30363d",
              color: "#e6edf3",
              border: "2px solid #00d685",
              borderRadius: "8px",
              width: 120,
              height: 60,
              fontSize: 10,
            },
          })

          newEdges.push({
            id: `in-${i}`,
            source: nodeId,
            target: accountId,
            animated: true,
            style: { stroke: "#00d685", strokeWidth: 3 },
            label: `IN: $${edge.amount?.toFixed(0) || '0'}`,
            labelStyle: { fill: "#00d685", fontSize: 11, fontWeight: "bold" },
          })
        })

        // Outgoing nodes (right side)
        topOutgoing.forEach((edge: any, i: number) => {
          const nodeId = edge.to
          const angle = (-Math.PI / 2) + (Math.PI / (topOutgoing.length + 1)) * (i + 1)
          const radius = 200
          const x = 400 + radius * Math.cos(angle)
          const y = 300 + radius * Math.sin(angle)

          newNodes.push({
            id: nodeId,
            position: { x, y },
            data: { label: nodeId },
            style: {
              background: "#30363d",
              color: "#e6edf3",
              border: "2px solid #ff6b6b",
              borderRadius: "8px",
              width: 120,
              height: 60,
              fontSize: 10,
            },
          })

          newEdges.push({
            id: `out-${i}`,
            source: accountId,
            target: nodeId,
            animated: true,
            style: { stroke: "#ff6b6b", strokeWidth: 3 },
            label: `OUT: $${edge.amount?.toFixed(0) || '0'}`,
            labelStyle: { fill: "#ff6b6b", fontSize: 11, fontWeight: "bold" },
          })
        })

        setNodes(newNodes)
        setEdges(newEdges)
        setLoading(false)
      } catch (err) {
        console.error("Failed to load graph:", err)
        setError("Failed to load graph data. The graph may be too large for this account.")
        setLoading(false)
      }
    }

    fetchGraph()
  }, [accountId, setNodes, setEdges])

  if (loading) {
    return (
      <div className="h-96 flex items-center justify-center text-muted-foreground">
        Loading graph...
      </div>
    )
  }

  if (error) {
    return (
      <div className="h-96 flex items-center justify-center text-destructive flex-col gap-2">
        <p>{error}</p>
        <p className="text-sm text-muted-foreground">Try viewing an account with fewer connections.</p>
      </div>
    )
  }

  if (nodes.length === 1) {
    return (
      <div className="h-96 flex items-center justify-center text-muted-foreground">
        No direct connections found for this account.
      </div>
    )
  }

  return (
    <div style={{ width: "100%", height: "600px" }}>
      <div className="mb-4 flex gap-4 text-sm">
        <div className="flex items-center gap-2">
          <div className="w-4 h-4 rounded bg-green-500"></div>
          <span className="text-muted-foreground">Incoming Transactions</span>
        </div>
        <div className="flex items-center gap-2">
          <div className="w-4 h-4 rounded bg-red-500"></div>
          <span className="text-muted-foreground">Outgoing Transactions</span>
        </div>
        <div className="text-muted-foreground ml-auto">
          Showing top 20 edges each (larger graphs are truncated for performance)
        </div>
      </div>
      <ReactFlow
        nodes={nodes}
        edges={edges}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        fitView
        backgroundVariant={BackgroundVariant.Dots}
        style={{ background: "#161b22" }}
      >
        <Background color="#30363d" gap={20} />
        <Controls />
      </ReactFlow>
    </div>
  )
}
