"""Intent Exchange HTTP API."""

from contextlib import asynccontextmanager

from dotenv import load_dotenv

load_dotenv(encoding="utf-8-sig")

from fastapi import Depends, FastAPI

from .auth import require_same_origin, router as auth_router
from .catalog import router as catalog_router
from .db import close_pool, connect, migrate
from .step_up import router as step_up_router
from .transactions import router as transactions_router


@asynccontextmanager
async def lifespan(_app):
    migrate()
    try:
        yield
    finally:
        close_pool()


app = FastAPI(title="Intent Exchange", lifespan=lifespan)
app.include_router(auth_router)
app.include_router(step_up_router)
app.include_router(transactions_router, prefix='/api', dependencies=[Depends(require_same_origin)])
app.include_router(catalog_router, prefix="/api", dependencies=[Depends(require_same_origin)])


@app.get("/api/health")
def health():
    with connect() as conn:
        conn.execute("SELECT 1")
    return {"status": "ok"}
