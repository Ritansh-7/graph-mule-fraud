@echo off
echo Setting up MuleFraud React Dashboard...

REM Check if Node.js is installed
where node >nul 2>nul
if %errorlevel% neq 0 (
    echo Error: Node.js is not installed. Please install Node.js 18+ first.
    exit /b 1
)

REM Install dependencies
echo Installing npm dependencies...
call npm install

REM Create .env.local file if it doesn't exist
if not exist .env.local (
    echo Creating .env.local file...
    (
        echo NEO4J_URI=bolt://localhost:7687
        echo NEO4J_USER=neo4j
        echo NEO4J_PASSWORD=change-me
        echo NEO4J_DATABASE=fraud
        echo PYTHON_API_URL=http://127.0.0.1:8000
    ) > .env.local
)

echo Setup complete!
echo Run 'npm run dev' to start the development server.
