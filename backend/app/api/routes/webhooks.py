import json

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.services.whatsapp.signatures import verify_subscription
from app.webhooks.whatsapp_webhook_service import WhatsAppWebhookService

router = APIRouter()


@router.get("/whatsapp")
def verify_whatsapp_webhook(
    hub_mode: str = Query("", alias="hub.mode"),
    hub_verify_token: str = Query("", alias="hub.verify_token"),
    hub_challenge: str = Query("", alias="hub.challenge"),
) -> PlainTextResponse:
    settings = get_settings()
    if not verify_subscription(hub_mode, hub_verify_token, settings.whatsapp_webhook_verify_token):
        raise HTTPException(status_code=403, detail="Webhook verification failed")
    return PlainTextResponse(hub_challenge)


@router.post("/whatsapp")
async def receive_whatsapp_webhook(request: Request, db: Session = Depends(get_db)) -> dict:
    body = await request.body()
    service = WhatsAppWebhookService()
    signature = request.headers.get("x-hub-signature-256")
    if not service.signature_is_valid(body, signature):
        raise HTTPException(status_code=403, detail="Invalid webhook signature")
    try:
        payload = json.loads(body.decode("utf-8") or "null")
    except json.JSONDecodeError:
        # A permanently invalid body must not be retried for days.
        return JSONResponse(status_code=200, content={"ok": True, "ignored": "invalid_payload"})
    if not isinstance(payload, dict):
        return JSONResponse(status_code=200, content={"ok": True, "ignored": "invalid_payload"})
    result = service.process(db, payload)
    return JSONResponse(status_code=result.status_code, content=result.body)
