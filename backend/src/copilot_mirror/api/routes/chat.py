from typing import Any

from fastapi import APIRouter, HTTPException

from copilot_mirror.api.schemas import ApproveRequest, ChatRequest
from copilot_mirror.api.service import run_approval, run_chat

router = APIRouter(tags=["chat"])


@router.post("/chat")
def chat(req: ChatRequest) -> dict[str, Any]:
    try:
        return run_chat(req)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/chat/approve")
def approve(req: ApproveRequest) -> dict[str, Any]:
    try:
        return run_approval(req)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
