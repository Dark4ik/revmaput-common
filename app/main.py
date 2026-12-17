from fastapi import FastAPI
from app.api import health, screening, knowledge
from fastapi.middleware.cors import CORSMiddleware
from ml.ml.router import router as ml_router

app = FastAPI(title="Rheuma Screening MVP", version="0.1.0")
app.include_router(ml_router)
app.include_router(health.router)
app.include_router(screening.router)
app.include_router(knowledge.router) 


app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:5174", "http://127.0.0.1:5174"], # Адреса вашего фронтенда
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
