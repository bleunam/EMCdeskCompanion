"""HTTP event server: iPhone Shortcuts and manual triggers become conversation triggers."""
import threading
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from brain.controller import Controller
from brain.triggers import Trigger
from brain.vault import Vault

MANUAL_KINDS = ("morning", "evening", "talk")


class AppEvent(BaseModel):
    type: Literal["app_open"]
    app: str


def create_app(
    vault: Vault,
    controller: Controller,
    cooldown_min: int,
    clock: Callable[[], datetime] = datetime.now,
) -> FastAPI:
    app = FastAPI(title="EMC Desk Companion events")
    lock = threading.Lock()
    state: dict[str, datetime | None] = {"last_trigger": None}

    @app.post("/event")
    def post_event(event: AppEvent) -> dict:
        now = clock()
        # Always logged: the vault is the record, even when no conversation starts.
        count = vault.log_phone(event.app, now)
        with lock:
            last = state["last_trigger"]
            in_cooldown = last is not None and now - last < timedelta(minutes=cooldown_min)
            triggered = False
            if not in_cooldown:
                triggered = controller.submit(Trigger("app_open", event.app))
                if triggered:
                    state["last_trigger"] = now
        return {"logged": True, "count": count, "triggered": triggered}

    @app.post("/trigger/{kind}")
    def post_trigger(kind: str) -> dict:
        if kind not in MANUAL_KINDS:
            raise HTTPException(status_code=404, detail=f"unknown trigger '{kind}'")
        return {"triggered": controller.submit(Trigger(kind))}

    @app.get("/health", response_class=PlainTextResponse)
    def health() -> str:
        return "ok"

    return app
