from fastapi import APIRouter

from app.api.v1.routes import assistant, documents, health, medicines, products, recognition

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(medicines.router)
api_router.include_router(products.router)
api_router.include_router(documents.router)
api_router.include_router(recognition.router)
api_router.include_router(assistant.router)
