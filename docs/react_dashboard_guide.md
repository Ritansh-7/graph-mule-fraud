# React Dashboard - Complete Implementation Guide

## Overview

A modern, high-performance fraud investigation dashboard built with Next.js 14, React, and shadcn/ui. This dashboard provides complete user profiles with all algorithm results, canonical graphs, and Neo4j visualizations - **without any lag**.

## What Was Built

### 1. Project Structure (`dashboard-react/`)

```
dashboard-react/
├── app/
│   ├── api/
│   │   ├── accounts/
│   │   │   ├── route.ts              # List accounts endpoint
│   │   │   └── [id]/route.ts         # Single account endpoint
│   │   └── graph/[id]/route.ts       # Graph data endpoint
│   ├── users/
│   │   ├── page.tsx                  # User list with virtual scrolling
│   │   └── [id]/page.tsx             # User profile with all details
│   ├── layout.tsx                    # Root layout
│   ├── page.tsx                      # Dashboard home
│   └── globals.css                   # Dark theme styles
├── components/
│   ├── ui/                           # shadcn/ui components
│   │   ├── button.tsx
│   │   ├── card.tsx
│   │   ├── input.tsx
│   │   ├── tabs.tsx
│   │   └── badge.tsx
│   ├── sidebar.tsx                   # Navigation sidebar
│   ├── canonical-graph.tsx           # React Flow graph
│   └── neo4j-graph.tsx               # Neo4j graph (vis-network)
├── lib/utils.ts                      # Utility functions
├── types/index.ts                    # TypeScript interfaces
├── package.json
├── tsconfig.json
├── tailwind.config.ts
├── next.config.js
└── README.md
```

### 2. Key Features

#### Performance Optimizations (No Lag)
- **Virtual Scrolling**: TanStack Virtual for handling 10,000+ accounts smoothly
- **Lazy Loading**: Graph components loaded on-demand using dynamic imports
- **Caching**: SWR for API response caching
- **Code Splitting**: Heavy components split into separate chunks
- **Server-Side Rendering**: Static generation where possible

#### User Profile Pages
When you click any user, you see:
- **Overview Tab**: Risk score, degrees, PageRank, financial metrics, reason codes, related accounts
- **Algorithms Tab**: Results from ALL algorithms used:
  - XGBoost Classifier
  - Graph Centrality (PageRank, Betweenness)
  - Community Detection (Louvain)
  - Turnover Ratio
  - Two-Hop Analysis
  - And more...
- **Canonical Graph Tab**: Interactive NetworkX-style graph using React Flow
- **Neo4j Graph Tab**: Live graph from Neo4j database using vis-network
- **Transactions Tab**: Complete transaction history
- **Timeline Tab**: Investigation timeline with chronological events

#### User List Page
- Virtual scrolling (handles 10,000+ accounts without lag)
- Search functionality
- Sort by risk score, in-degree, out-degree
- Risk category badges (HIGH/MEDIUM/LOW)
- Quick view button to navigate to profile

#### Dashboard Home
- Overview metrics (accounts, alerts, rings, transactions)
- Recent high-risk accounts
- System status indicators

### 3. Technology Stack

- **Frontend Framework**: Next.js 14 (App Router)
- **UI Library**: React 18
- **Language**: TypeScript
- **UI Components**: shadcn/ui (Radix UI primitives)
- **Styling**: Tailwind CSS
- **Graph Visualization**:
  - React Flow for canonical graphs
  - vis-network for Neo4j graphs
- **Data Fetching**: SWR for caching
- **Virtual Scrolling**: TanStack Virtual
- **Icons**: Lucide React

## Setup Instructions

### 1. Install Dependencies

```powershell
cd dashboard-react
npm install
```

Or use the setup script:
```powershell
# Windows
setup.bat

# Linux/Mac
bash setup.sh
```

### 2. Configure Environment

Create `.env.local` file:
```env
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_password
NEO4J_DATABASE=fraud
PYTHON_API_URL=http://127.0.0.1:8000
```

### 3. Start Development Server

```powershell
npm run dev
```

Open http://localhost:3000

### 4. Start Python Backend (Required for Real Data)

In a separate terminal:
```powershell
cd D:\MuleFraud
uv run --active alembic upgrade head
uv run --active uvicorn fraud_platform.api.main:app --reload --port 8000
```

### 5. Optional: Start Neo4j

If you want live Neo4j graph visualization:
1. Install and start Neo4j
2. Export your graph data:
```powershell
uv run --active python scripts/export_to_neo4j.py --dataset synthetic --clear
```

## Connecting to Real Data

Currently, the dashboard uses mock data. To connect to your real Python backend:

### 1. Update API Routes

Edit `app/api/accounts/[id]/route.ts`:
```typescript
// Replace mock data with:
const response = await fetch(`${process.env.PYTHON_API_URL}/accounts/${accountId}`)
const data = await response.json()
return NextResponse.json(data)
```

### 2. Add Backend Endpoints

You may need to add these endpoints to your FastAPI backend:

```python
# Get account list
@app.get("/accounts")
async def get_accounts(limit: int = 100, offset: int = 0, search: str = ""):
    # Return list of accounts with pagination
    pass


# Get single account with all details
@app.get("/accounts/{account_id}")
async def get_account(account_id: str):
    # Return account profile with:
    # - Account details
    # - Algorithm results
    # - Transactions
    # - Related accounts
    pass


# Get graph data for visualization
@app.get("/graph/{account_id}")
async def get_graph(account_id: str):
    # Return nodes and edges for graph visualization
    pass
```

### 3. Load from Parquet Files

For quick integration without API changes, you can create API routes that read directly from Parquet:

```typescript
// In app/api/accounts/[id]/route.ts
import { readFileSync } from 'fs'
import path from 'path'

const dataDir = path.join(process.cwd(), '..', 'data', 'processed', 'synthetic', 'graph', 'snapshots')
// Read and parse Parquet files
```

## Performance Tips

1. **Virtual Scrolling**: Already implemented - handles 10,000+ accounts smoothly
2. **Lazy Loading**: Graph components load only when tab is opened
3. **Debounced Search**: Add debounce to search input for better performance
4. **Pagination**: Server-side pagination for API calls
5. **Caching**: SWR caches API responses automatically

## Customization

### Change Colors
Edit `app/globals.css`:
```css
:root {
  --primary: 142.1 76.2% 36.3%;  /* Green accent */
  --background: 222.2 84% 4.9%; /* Dark background */
}
```

### Add New Algorithm Display
Edit `app/users/[id]/page.tsx` and add to `mockAlgorithmResults` array.

### Customize Graph Layout
Edit `components/canonical-graph.tsx` or `components/neo4j-graph.tsx` to change graph styling.

## Deployment

### Build for Production
```powershell
npm run build
npm start
```

### Deploy to Vercel
```powershell
vercel
```

### Deploy with Docker
Create `Dockerfile`:
```dockerfile
FROM node:18-alpine
WORKDIR /app
COPY package*.json ./
RUN npm ci --only=production
COPY . .
RUN npm run build
EXPOSE 3000
CMD ["npm", "start"]
```

## Troubleshooting

### Node.js Version Error
Ensure you have Node.js 18+ installed:
```powershell
node --version
```

### Port Already in Use
Change port in `package.json`:
```json
"dev": "next dev -p 3001"
```

### API Connection Failed
Ensure Python backend is running on port 8000:
```powershell
curl http://127.0.0.1:8000/docs
```

### Graph Not Loading
Check browser console for errors. Ensure vis-network is installed:
```powershell
npm install vis-network
```

## Next Steps

1. **Connect to Real Data**: Update API routes to fetch from your Python backend
2. **Add Real-Time Updates**: Implement WebSocket for live alerts
3. **Add Authentication**: Integrate with your auth system
4. **Export Features**: Add PDF/Excel export for reports
5. **Case Management**: Add workflow for case creation and resolution
6. **Annotations**: Allow analysts to add notes to investigations

## Support

For issues or questions:
- Check the main project README
- Review Neo4j integration guide: `docs/neo4j_integration.md`
- Check dashboard-react README: `dashboard-react/README.md`
