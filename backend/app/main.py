from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.app.api.routes.purchase_orders import router as purchase_orders_router
from backend.app.api.routes.uploads import router as uploads_router
from backend.app.core.config import settings
from backend.app.core.security import verify_api_key

app = FastAPI(title="PO Automation API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health_check():
    return {"status": "ok"}


app.include_router(uploads_router, dependencies=[Depends(verify_api_key)])
app.include_router(purchase_orders_router, dependencies=[Depends(verify_api_key)])

FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"
if FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")