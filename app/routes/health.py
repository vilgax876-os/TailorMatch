"""Health check and root endpoint routes."""

from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check():
    """Health check endpoint for monitoring and load balancers."""
    return {
        "status": "healthy",
        "service": "TailorMatch API",
        "version": "0.1.0",
    }


@router.get("/")
async def root():
    """Root endpoint with API info."""
    return {
        "name": "TailorMatch API",
        "version": "0.1.0",
        "description": "AI-powered resume tailoring and candidate matching engine",
        "docs": "/docs",
    }