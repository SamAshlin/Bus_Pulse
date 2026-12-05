# The Playwright Python image ships Chromium and all of its system
# dependencies. Keep this tag in sync with playwright==1.65.3 in
# requirements.txt.
FROM mcr.microsoft.com/playwright/python:v1.65.3-noble

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PLAYWRIGHT_HEADLESS=true \
    PORT=8000

WORKDIR /app

# Install dependencies before copying application code so source
# changes do not invalidate the dependency layer.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# cities.json lives under app/data and is required at runtime.
COPY --chown=pwuser:pwuser app ./app

# The base image provides the non-root pwuser user.
USER pwuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ.get('PORT', '8000') + '/api/health', timeout=3)"

CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port \"${PORT:-8000}\""]
