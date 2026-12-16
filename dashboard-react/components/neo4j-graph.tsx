"use client"

import { useEffect, useRef, useState } from "react"
import ReactFlow, {
  Node,
  Edge,
  Background,
  useNodesState,
  useEdgesState,
  BackgroundVariant,
} from "reactflow"
import "reactflow/dist/style.css"

interface Neo4jGraphProps {
  accountId: string
}

export default function Neo4jGraph({ accountId }: Neo4jGraphProps) {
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

        // Tree/radial layout - central node in middle, others radiating out
        const centerX = 400
        const centerY = 300
        const innerRadius = 80
        const outerRadius = 180

        // Separate incoming and outgoing nodes
        const incomingNodes = (data.nodes || []).filter((n: any) => n.id !== accountId && (data.edges || []).some((e: any) => e.to === accountId && e.from === n.id))
        const outgoingNodes = (data.nodes || []).filter((n: any) => n.id !== accountId && (data.edges || []).some((e: any) => e.from === accountId && e.to === n.id))

        // Central node
        newNodes.push({
          id: accountId,
          position: { x: centerX, y: centerY },
          data: { label: accountId },
          style: {
            background: "#00d685",
            color: "#fff",
            border: "3px solid #fff",
            borderRadius: "50%",
            width: 80,
            height: 80,
            fontSize: 14,
            fontWeight: "bold",
          },
        })

        // Incoming nodes (left side) - limit to 8
        incomingNodes.slice(0, 8).forEach((node: any, i: number) => {
          const angle = Math.PI * 0.7 + (Math.PI * 0.6 * i) / Math.max(incomingNodes.slice(0, 8).length, 1)
          const x = centerX + innerRadius * Math.cos(angle)
          const y = centerY + innerRadius * Math.sin(angle)

          newNodes.push({
            id: node.id,
            position: { x, y },
            data: { label: node.id },
            style: {
              background: "#30363d",
              color: "#fff",
              border: "3px solid #00d685",
              borderRadius: "8px",
              width: 100,
              height: 50,
              fontSize: 12,
              fontWeight: "bold",
            },
          })
        })

        // Outgoing nodes (right side) - limit to 8
        outgoingNodes.slice(0, 8).forEach((node: any, i: number) => {
          const angle = -Math.PI * 0.7 + (Math.PI * 0.6 * i) / Math.max(outgoingNodes.slice(0, 8).length, 1)
          const x = centerX + innerRadius * Math.cos(angle)
          const y = centerY + innerRadius * Math.sin(angle)

          newNodes.push({
            id: node.id,
            position: { x, y },
            data: { label: node.id },
            style: {
              background: "#30363d",
              color: "#fff",
              border: "3px solid #ff6b6b",
              borderRadius: "8px",
              width: 100,
              height: 50,
              fontSize: 12,
              fontWeight: "bold",
            },
          })
        })

        // Edges - only between displayed nodes
        const displayedNodeIds = new Set(newNodes.map((n) => n.id))
        (data.edges || [])
          .filter((e: any) => displayedNodeIds.has(e.from) && displayedNodeIds.has(e.to))
          .slice(0, 20)
          .forEach((edge: any, i: number) => {
            newEdges.push({
              id: `edge-${i}`,
              source: edge.from,
              target: edge.to,
              style: {
                stroke: edge.to === accountId ? "#00d685" : "#ff6b6b",
                strokeWidth: 2,
              },
              animated: false,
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
        Loading Neo4j graph...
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
    <div style={{ width: "100%", height: "500px" }}>
      <div className="mb-4 p-3 bg-muted/50 rounded-lg text-sm text-muted-foreground">
        <strong>Neo4j Radial View:</strong> Tree-style layout with central account and radiating connections.
        Green borders = Incoming, Red borders = Outgoing.
        <br />
        <span className="text-xs">Showing top 8 nodes each side (larger graphs are truncated for performance)</span>
      </div>
      <ReactFlow
        nodes={nodes}
        edges={edges}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        fitView
        nodesDraggable={false}
        nodesConnectable={false}
        elementsSelectable={false}
        zoomOnScroll={false}
        panOnScroll={false}
        backgroundVariant={BackgroundVariant.Dots}
        style={{ background: "#161b22" }}
      >
        <Background color="#30363d" gap={20} />
      </ReactFlow>
    </div>
  )
}
