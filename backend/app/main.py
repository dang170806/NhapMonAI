"""FastAPI application entry point."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api.v1 import router as api_v1_router
from backend.app.core.config import APP_TITLE, APP_VERSION
from backend.app.services.models import registry

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    registry.load_all()
    yield


app = FastAPI(
    title=APP_TITLE,
    version=APP_VERSION,
    description="HK monitoring models plus separate Oyster and Cobia benchmark models.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1", "http://localhost"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
app.include_router(api_v1_router)


@app.get("/")
def root():
    return {"name": APP_TITLE, "version": APP_VERSION, "docs": "/docs", "health": "/api/v1/health"}

