from fastapi import FastAPI

from backend.app.api.routes.uploads import router as uploads_router

app = FastAPI(title="PO Automation API")


@app.get("/health")
def health_check():
    return {"status": "ok"}


app.include_router(uploads_router)