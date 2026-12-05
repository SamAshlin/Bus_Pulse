# BusPulse Backend — Docker

This document describes the backend container only. The frontend is still
started separately with `npm run dev` or its own production build.

> The image has **not** been built or run on this machine because Docker is
> not installed here. The commands below are for a Docker-enabled machine.

## Versions

| Component | Version |
| --- | --- |
| Base image | `mcr.microsoft.com/playwright/python:v1.65.3-noble` |
| Python package | `playwright==1.65.3` |
| Python in the image | 3.12 |
| Chromium | Included in the Playwright base image |

The image tag and the Python package must stay on the same Playwright
release. Chromium is **not** installed again during the build.

## Prerequisites

- Docker Engine 24+ or Docker Desktop
- Docker Compose v2 (only needed for the Compose workflow)
- Roughly 3–4 GB of free disk space
- Network access during the build to download Python packages
- Network access at runtime, because the scrapers open public bus sites

## Build

From the repository root:

```bash
docker build -f backend/Dockerfile -t buspulse-backend:local ./backend
```

Or from the `backend` directory:

```bash
cd backend
docker build -t buspulse-backend:local .
```

The build context is `backend/`, so `backend/.dockerignore` is used.
`app/data/cities.json` is deliberately included in the image.

## Run

```bash
docker run --rm --init --shm-size=1g \
  -p 8000:8000 \
  -e MONGODB_URI="mongodb://host.docker.internal:27017" \
  -e DATABASE_NAME="bus_aggregator" \
  -e SCRAPER_TIMEOUT_SECONDS="300" \
  -e CORS_ORIGINS="http://localhost:5173,http://127.0.0.1:5173" \
  --add-host=host.docker.internal:host-gateway \
  buspulse-backend:local
```

On Docker Desktop, `--add-host` is not required, but it is harmless. On
Linux, it makes `host.docker.internal` resolve to the host.

The container listens on `0.0.0.0:8000` by default. `--init` and
`--shm-size=1g` are strongly recommended for Chromium.

To use a different host port, change only the left side of `-p`:

```bash
-p 8080:8000
```

## Docker Compose

```bash
docker compose up --build
docker compose down
```

The Compose file maps host port `8000` to container port `8000`, adds
`init`, gives Chromium 1 GB of shared memory, and configures
`host.docker.internal`. Override the host port with:

```bash
BACKEND_PORT=8080 docker compose up --build
```

Compose reads a root-level `.env` file for substitutions. That file is
ignored by Git and is not copied into the image. Alternatively export the
variables in your shell before running Compose.

No MongoDB container is started. MongoDB is used only for best-effort
search logging; the API still works when MongoDB is unavailable, but a
warning is logged after each completed search.

## Environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `PORT` | `8000` | Port Uvicorn binds to inside the container. |
| `PLAYWRIGHT_HEADLESS` | `true` | Run Chromium without a display server. Keep `true` in Docker. Set `false` only for local visual debugging. |
| `MONGODB_URI` | `mongodb://localhost:27017` in code; Compose uses `mongodb://host.docker.internal:27017` | MongoDB connection string. |
| `DATABASE_NAME` | `bus_aggregator` | MongoDB database name. |
| `SCRAPER_TIMEOUT_SECONDS` | `300` | Safety timeout for one provider. |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Comma-separated frontend origins allowed by CORS. |

No credentials or API keys are used by the backend, and no secrets are
baked into the image. Pass environment values with `-e`, `--env-file`, or
Compose instead of editing the Dockerfile.

Example with an environment file:

```bash
docker run --rm --init --shm-size=1g -p 8000:8000 \
  --env-file backend/.env \
  --add-host=host.docker.internal:host-gateway \
  buspulse-backend:local
```

The application calls `load_dotenv()`, but `.env` files are excluded from
the image by `.dockerignore`. Use `--env-file` or a bind mount if you want
the app to read a file at runtime.

## Verify the API

```bash
curl http://localhost:8000/api/health
# {"status":"healthy"}

curl http://localhost:8000/api/cities
# {"cities":[...],"total":<number>}

curl "http://localhost:8000/api/search/buses?from=Chennai&to=Coimbatore&travel_date=$(date +%F)"
```

PowerShell equivalent for the date:

```powershell
$today = Get-Date -Format "yyyy-MM-dd"
curl.exe "http://localhost:8000/api/search/buses?from=Chennai&to=Coimbatore&travel_date=$today"
```

To watch the SSE stream:

```bash
curl -N "http://localhost:8000/api/search/buses/stream?from=Chennai&to=Coimbatore&travel_date=$(date +%F)"
```

A real search launches three Chromium browsers and can take tens of
seconds. `/api/health` and `/api/cities` are the quickest checks.

## Troubleshooting Playwright and Chromium

**`Executable doesn't exist` or the browser fails immediately**

- Confirm the image tag matches `playwright==1.65.3` in
  `backend/requirements.txt`.
- Rebuild without cache after changing the Playwright version:

  ```bash
  docker build --no-cache -f backend/Dockerfile -t buspulse-backend:local ./backend
  ```

- Do not run `playwright install` as a separate image layer. The base image
  already contains the matching Chromium build.

**Chromium crashes or pages die under load**

- Use `--shm-size=1g` (Compose already sets `shm_size: "1gb"`), or use
  `--ipc=host`.
- Check the container logs:

  ```bash
  docker logs -f <container-id>
  ```

**Browser processes are left running**

- Run the container with `--init` (Compose uses `init: true`).
- The scrapers close their browser in a `finally` block, and the manager
  cancels pending provider tasks when a stream is cancelled. A remaining
  thread can still take time to finish if the remote site is unresponsive;
  `SCRAPER_TIMEOUT_SECONDS` bounds that wait.

**A search never returns and no browser starts**

- Check that the container has outbound internet access.
- Confirm `PLAYWRIGHT_HEADLESS=true`. The container has no display server.
- Try a single Chromium launch inside the image:

  ```bash
  docker run --rm -it --shm-size=1g --entrypoint /bin/bash buspulse-backend:local
  python - <<'PY'
  from playwright.sync_api import sync_playwright

  with sync_playwright() as p:
      browser = p.chromium.launch(headless=True)
      page = browser.new_page()
      page.goto("https://example.com", timeout=30000)
      print(page.title())
      browser.close()
  PY
  ```

**MongoDB warnings**

- `[MongoDB] Search logging did not complete` means the configured MongoDB
  is unreachable. The API and search stream still work.
- When MongoDB runs on the host, make sure it listens on an address the
  container can reach, and use `host.docker.internal` (or a remote URI).
  A MongoDB instance bound only to `127.0.0.1` is not reachable from the
  container.

**SSE is buffered behind a proxy**

- The backend already sends `Cache-Control: no-cache, no-transform`,
  `Connection: keep-alive`, and `X-Accel-Buffering: no`.
- Disable response buffering in the reverse proxy as well.

**Architecture mismatch**

- The tag `v1.65.3-noble` is multi-architecture. On Apple Silicon it
  resolves to arm64. Use `v1.65.3-noble-amd64` only if you explicitly need
  an amd64 image.

## Security note

The image runs Uvicorn and Chromium as the base image's non-root `pwuser`.
Playwright disables the Chromium sandbox by default. For a stricter
production deployment, add Playwright's recommended seccomp profile and
review the container's network egress policy.
