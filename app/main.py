from fastapi import FastAPI
from app.api import health, screening

app = FastAPI(title="Rheuma Screening MVP", version="0.1.0")
app.include_router(health.router)
app.include_router(screening.router)