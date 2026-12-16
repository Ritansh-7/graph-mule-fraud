# Quick Start - React Dashboard

## Prerequisites
- Node.js 18+ installed
- Python backend running (optional for mock data)

## 5-Minute Setup

### 1. Install Dependencies
```powershell
cd dashboard-react
npm install
```

### 2. Start the Dashboard
```powershell
npm run dev
```

### 3. Open Browser
Go to http://localhost:3000

## What You'll See

### Dashboard Home (`/`)
- Overview metrics
- Recent high-risk accounts
- System status

### Accounts Page (`/users`)
- List of 10,000+ accounts (virtual scrolling - no lag!)
- Search and sort
- Click "View" to see profile

### Account Profile (`/users/ACC-00001`)
- **Overview**: Risk score, degrees, PageRank, financial metrics
- **Algorithms**: XGBoost, Graph Centrality, Community Detection, etc.
- **Canonical Graph**: Interactive network graph
- **Neo4j Graph**: Live graph visualization
- **Transactions**: Transaction history
- **Timeline**: Investigation events

## Connecting to Real Data

The dashboard currently uses mock data. To connect to your real Python backend:

1. Start your Python API:
```powershell
cd D:\MuleFraud
uv run --active uvicorn fraud_platform.api.main:app --reload --port 8000
```

2. Update API routes in `dashboard-react/app/api/` to fetch from http://127.0.0.1:8000

3. See `docs/react_dashboard_guide.md` for detailed instructions

## Performance Features

- ✅ Virtual scrolling (10,000+ accounts, no lag)
- ✅ Lazy loading for graphs
- ✅ Caching with SWR
- ✅ Code splitting
- ✅ Server-side rendering

## Next Steps

- Read `dashboard-react/README.md` for full documentation
- Read `docs/react_dashboard_guide.md` for integration guide
- Connect to your Python backend for real data
- Set up Neo4j for live graph visualization
