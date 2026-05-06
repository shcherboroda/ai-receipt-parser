from fastapi import APIRouter


router = APIRouter()


@router.get(
    "/health",
    tags=["health"],
)
async def getHealth() -> dict[str, str]:
    return {
        "status": "ok",
    }
