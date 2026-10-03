import json

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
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
        payload = json.loads(body.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON") from exc
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Invalid JSON")
    service.process(db, payload)
    return {"ok": True}
