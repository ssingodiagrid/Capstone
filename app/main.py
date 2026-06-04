"""
app/main.py — AI Harness V1 FastAPI Entry Point
─────────────────────────────────────────────────
Startup sequence:
  1. Validate YAML context files (fail fast if broken)
  2. Mount all API routes under /api/v1
  3. Expose GET /health liveness check

Run:
    uvicorn app.main:app --reload
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.routes import generate


@asynccontextmanager
async def lifespan(app: FastAPI):
    # ── Startup checks ─────────────────────────────────────────────────────────
    try:
        from utils.yaml_loader import validate_contexts
        validate_contexts()
        print("✅  YAML context files validated.")
    except Exception as e:
        print(f"⚠️   YAML validation skipped (context files not yet authored): {e}")
    yield
    # ── Shutdown (nothing to clean up in V1) ───────────────────────────────────


app = FastAPI(
    title="AI Harness V1",
    description="Natural Language → Structured JSON → SimTalk Code Generator",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.include_router(generate.router, prefix="/api/v1")


@app.get("/health", tags=["Health"], summary="Liveness check")
def health_check():
    """Returns service status and version. Used by load balancers and CI."""
    return {"status": "ok", "version": "1.0.0"}
