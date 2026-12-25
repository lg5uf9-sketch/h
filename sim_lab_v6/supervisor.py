"""Deterministic router. No LLM, no tools, no scores: it reads labels that agents wrote and names the next stage."""
from .config import CONTINUE_CATEGORIES


def next_stage(status: str, category: str | None, anchor_ok: bool) -> str:
    if status == "pending":
        return "startup_judge"
    if category == "unclear":
        return "human_queue"
    if category not in CONTINUE_CATEGORIES:
        return "stop"
    return "field_fill" if anchor_ok else "unverified"
