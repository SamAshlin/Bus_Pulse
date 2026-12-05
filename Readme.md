# Bus Pulse

Repository: https://github.com/SamAshlin/Bus_Pulse

## Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

## Backend Setup

```bash
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
playwright install --with-deps chromium
uvicorn app.main:app --reload
```

## Docker Setup

```bash
docker build -t buspulse-backend ./backend
docker run -p 8000:8000 buspulse-backend
```

**Note:** For better deployment results, use a Docker image with Playwright and Chromium installed.