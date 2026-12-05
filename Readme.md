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

The backend image is based on the official Playwright Python image, so
Chromium and its system dependencies are already included.

```bash
docker build -f backend/Dockerfile -t buspulse-backend:local ./backend
docker run --rm --init --shm-size=1g -p 8000:8000 buspulse-backend:local
```

See [DOCKER.md](DOCKER.md) for environment variables, Compose, API
verification, and Playwright troubleshooting.