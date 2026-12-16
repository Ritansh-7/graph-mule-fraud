"use client"

import Link from "next/link"
import { usePathname } from "next/navigation"
import { Home, Users, AlertTriangle, FileText, Settings, Database, Activity, Brain } from "lucide-react"
import { cn } from "@/lib/utils"

const navItems = [
  { href: "/", label: "Dashboard", icon: Home },
  { href: "/users", label: "Accounts", icon: Users },
  { href: "/alerts", label: "Alerts", icon: AlertTriangle },
  { href: "/communities", label: "Communities", icon: Database },
  { href: "/transactions", label: "Transactions", icon: Activity },
  { href: "/models", label: "Models", icon: Brain },
  { href: "/reports", label: "Reports", icon: FileText },
  { href: "/settings", label: "Settings", icon: Settings },
]

export function Sidebar() {
  const pathname = usePathname()

  return (
    <div className="w-64 border-r border-border bg-card h-screen fixed left-0 top-0 p-4">
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-primary">MuleFraud</h1>
        <p className="text-sm text-muted-foreground">Fraud Detection Platform</p>
      </div>

      <nav className="space-y-2">
        {navItems.map((item) => {
          const Icon = item.icon
          const isActive = pathname === item.href

          return (
            <Link
              key={item.href}
              href={item.href}
              className={cn(
                "flex items-center gap-3 px-4 py-3 rounded-lg transition-colors",
                isActive
                  ? "bg-primary text-primary-foreground"
                  : "text-muted-foreground hover:bg-accent hover:text-accent-foreground"
              )}
            >
              <Icon className="h-5 w-5" />
              <span>{item.label}</span>
            </Link>
          )
        })}
      </nav>

      <div className="absolute bottom-4 left-4 right-4">
        <div className="border-t border-border pt-4">
          <p className="text-xs text-muted-foreground">
            Graph-Based Fraud Intelligence
          </p>
        </div>
      </div>
    </div>
  )
}
