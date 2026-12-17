from fastapi import FastAPI
from app.config import settings
from app.api import health, screening, knowledge, account, auth
from fastapi.middleware.cors import CORSMiddleware
from ml.ml.router import router as ml_router

app = FastAPI(title="Rheuma Screening MVP", version="0.1.0")
app.include_router(ml_router)
app.include_router(health.router)
app.include_router(screening.router)
app.include_router(knowledge.router)
app.include_router(auth.router)
app.include_router(account.router)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.site_origin],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Content-Type", "X-Portal-User"],
)


@app.middleware("http")
async def private_responses(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith(("/account/", "/screening/")):
        response.headers["Cache-Control"] = "private, no-store"
    return response
