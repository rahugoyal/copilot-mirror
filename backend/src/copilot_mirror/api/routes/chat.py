from typing import Any

from fastapi import APIRouter

from copilot_mirror.api.schemas import ApproveRequest, ChatRequest
from copilot_mirror.api.service import run_approval, run_chat

router = APIRouter(tags=["chat"])


@router.post("/chat")
def chat(req: ChatRequest) -> dict[str, Any]:
    return run_chat(req)


@router.post("/chat/approve")
def approve(req: ApproveRequest) -> dict[str, Any]:
    return run_approval(req)
