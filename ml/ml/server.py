"""Локальный запуск FastAPI-стенда ML-модуля: python -m ml.server"""

from __future__ import annotations

import uvicorn
from fastapi import FastAPI
from fastapi.responses import RedirectResponse

from ml.config import MLConfig
from ml.router import router as ml_router

app = FastAPI(
    title="РевмаПуть — ML-модуль",
    version="1.0.0",
)
app.include_router(ml_router)


@app.get("/", include_in_schema=False)
def root_redirect() -> RedirectResponse:
    return RedirectResponse(url="/docs")


if __name__ == "__main__":
    cfg = MLConfig.from_env()
    print(
        f"ML server starting | gigachat_configured={cfg.is_gigachat_configured} "
        f"| model={cfg.gigachat_model} | verify_ssl={cfg.gigachat_verify_ssl}"
    )
    uvicorn.run(app, host="127.0.0.1", port=8000)
