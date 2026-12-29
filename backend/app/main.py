from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.routers.auth import router as auth_router

from app.routers.auth import router as auth_router
from app.routers.groups import router as groups_router
from app.routers.expenses import router as expenses_router
from app.routers.settlements import router as settlements_router
from app.routers.analytics import router as analytics_router
from app.routers.receipts import router as receipts_router

app = FastAPI(
    title="SplitLedger API",
    version="0.1.0",
)

app.include_router(auth_router)
app.include_router(groups_router)
app.include_router(expenses_router)
app.include_router(settlements_router)
app.include_router(analytics_router)
app.include_router(receipts_router)

@app.get("/health", tags=["System"])
async def health_check():
    return {"status": "ok", "service": "splitledger"}


@app.get("/health/db", tags=["System"])
async def db_health_check(db: AsyncSession = Depends(get_db)):
    result = await db.execute(text("SELECT 1"))
    value = result.scalar()
    return {"status": "ok", "database": "connected", "result": value}