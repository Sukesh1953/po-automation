from fastapi import FastAPI

app = FastAPI(title="PO Automation API")


@app.get("/health")
def health_check():
    return {"status": "ok"}
