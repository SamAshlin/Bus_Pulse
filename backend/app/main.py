
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.cities import router as cities_router
from app.api.search import router as search_router
from app.config import CORS_ORIGINS


app = FastAPI(
    title="Bus Aggregator API",
    description="Unified bus search API",
    version="1.0.0"
)


# ---------------------------------------------
# CORS
# ---------------------------------------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(CORS_ORIGINS),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------
# Routes
# ---------------------------------------------

app.include_router(cities_router)
app.include_router(search_router)


@app.get("/")
async def root():

    return {
        "message": "Bus Aggregator API is running"
    }


@app.get("/api/health")
async def health():

    return {
        "status": "healthy"
    }