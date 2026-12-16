# MuleFraud Dashboard - React/Next.js

A modern, high-performance fraud investigation dashboard built with Next.js 14, React, and shadcn/ui.

## Features

- **Performance Optimized**: Virtual scrolling for large datasets, lazy loading for graph components
- **Complete User Profiles**: View all algorithm results, canonical graphs, and Neo4j visualizations
- **Modern UI**: Dark theme with shadcn/ui components
- **Interactive Graphs**: React Flow for canonical graphs, vis-network for Neo4j graphs
- **Responsive Design**: Works on desktop and tablet

## Tech Stack

- **Frontend**: Next.js 14 (App Router), React 18, TypeScript
- **UI Components**: shadcn/ui (Radix UI primitives)
- **Styling**: Tailwind CSS
- **Graph Visualization**: React Flow, vis-network
- **Data Fetching**: SWR for caching, Next.js API routes
- **Performance**: TanStack Virtual for virtual scrolling

## Setup

### Prerequisites

- Node.js 18+ installed
- Python backend running on http://127.0.0.1:8000
- Neo4j running (optional, for graph visualization)

### Installation

```bash
cd dashboard-react
npm install
```

### Development

```bash
npm run dev
```

Open http://localhost:3000

### Build for Production

```bash
npm run build
npm start
```

## Project Structure

```
dashboard-react/
├── app/
│   ├── api/              # API routes (proxy to Python backend)
│   │   ├── accounts/     # Account endpoints
│   │   └── graph/        # Graph data endpoints
│   ├── users/            # User pages
│   │   ├── [id]/         # User profile page
│   │   └── page.tsx      # User list page
│   ├── layout.tsx        # Root layout
│   ├── page.tsx          # Home/Dashboard page
│   └── globals.css       # Global styles
├── components/
│   ├── ui/               # shadcn/ui components
│   ├── sidebar.tsx       # Navigation sidebar
│   ├── canonical-graph.tsx  # React Flow graph
│   └── neo4j-graph.tsx   # Neo4j graph visualization
├── lib/
│   └── utils.ts          # Utility functions
├── types/
│   └── index.ts          # TypeScript interfaces
└── package.json
```

## Pages

### Dashboard (`/`)
- Overview metrics (accounts, alerts, rings, transactions)
- Recent high-risk accounts
- System status

### Accounts (`/users`)
- Virtual scrolling list of all accounts (handles 10,000+ accounts smoothly)
- Search and sort functionality
- Risk category badges
- Quick view button

### Account Profile (`/users/[id]`)
- **Overview Tab**: Risk score, degrees, PageRank, financial metrics, reason codes, related accounts
- **Algorithms Tab**: Results from all algorithms (XGBoost, Graph Centrality, Community Detection, etc.)
- **Canonical Graph Tab**: Interactive NetworkX-style graph using React Flow
- **Neo4j Graph Tab**: Live graph from Neo4j database using vis-network
- **Transactions Tab**: Transaction history
- **Timeline Tab**: Investigation timeline with events

## Performance Optimizations

1. **Virtual Scrolling**: Only renders visible items in large lists
2. **Lazy Loading**: Graph components loaded on-demand
3. **Caching**: SWR for API response caching
4. **Server-Side Rendering**: Static generation where possible
5. **Code Splitting**: Dynamic imports for heavy components

## Connecting to Python Backend

The dashboard connects to your Python FastAPI backend through Next.js API routes. Update the API routes in `app/api/` to fetch real data:

```typescript
// Example in app/api/accounts/[id]/route.ts
const response = await fetch(`http://127.0.0.1:8000/accounts/${accountId}`)
const data = await response.json()
```

## Connecting to Neo4j

For live Neo4j graph visualization:

1. Set environment variables:
```env
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_password
```

2. Update the Neo4j graph component to query real data using the neo4j JavaScript driver

## Customization

### Colors
Edit `app/globals.css` to customize the dark theme colors:

```css
:root {
  --primary: 142.1 76.2% 36.3%;  /* Green accent */
  --background: 222.2 84% 4.9%; /* Dark background */
  --foreground: 210 40% 98%;    /* Light text */
}
```

### Adding New Tabs
Add new tabs in `app/users/[id]/page.tsx` by extending the TabsList and TabsContent components.

## Future Enhancements

- [ ] Real-time WebSocket updates for live alerts
- [ ] Advanced filtering and search
- [ ] Export to PDF/Excel
- [ ] Case management workflow
- [ ] Annotation system for investigations
- [ ] Collaborative investigation features
