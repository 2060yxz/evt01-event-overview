from fastapi import FastAPI

from .api import router

app = FastAPI(title="EVT-01 活动总览与推进", version="0.1.0")
app.include_router(router)


@app.get("/healthz")
def healthz():
    return {"ok": True}
