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

**Note:** For better deployment results, install Playwright using a Docker image with Chromium.