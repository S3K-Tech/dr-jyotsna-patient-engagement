"""Clinic knowledge and Gemini replies.

The WhatsApp FAQ assistant does not call this module. Patient questions are
answered from saved FAQ rows only.

This service remains for any non-WhatsApp use. It must not diagnose, prescribe,
or make an individual treatment decision.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.models.knowledge import KnowledgeBaseDocument

logger = logging.getLogger(__name__)

HANDOFF_REPLY = (
    "I can't help with a diagnosis, medication, or a personal treatment decision. "
    "A clinician at Dr. Jyotsna Jagtap's ENT Hospital & Rhinoplasty Center needs to assess you. "
    "Please call the clinic or reply with a convenient time and the team will follow up."
)

_PERSONAL_MEDICAL = re.compile(
    r"("
    r"\bdiagnos(e|is|ing)\b|"
    r"\bprescri(be|ption|bing)\b|"
    r"\b(medication|medicine|dosage|dose)s?\b|"
    r"\bshould i take\b|"
    r"\bcan i take\b|"
    r"\bwhat(?:'s| is) wrong with me\b|"
    r"\bdo i have\b|"
    r"\bmy (scan|report|symptoms|condition|surgery)\b|"
    r"\bis it (cancer|a tumor|a tumour|serious)\b|"
    r"\btreatment plan\b"
    r")",
    re.IGNORECASE,
)

_UNSAFE_REPLY = re.compile(
    r"(\bi diagnose\b|\byou have\b|\btake \d+\s*mg\b|\bprescription is\b)",
    re.IGNORECASE,
)

SYSTEM_INSTRUCTION = """You are the WhatsApp information assistant for Dr. Jyotsna Jagtap's ENT Hospital & Rhinoplasty Center.

You answer only from the clinic knowledge base provided in the prompt. If the knowledge base does not contain the answer, say so and invite the person to contact the clinic.

You must never:
- diagnose a patient
- prescribe medication or suggest a dose
- interpret personal symptoms, scans, or reports
- give individualized treatment decisions
- claim to replace the doctor

If the person asks for any of those, set handoff to true and use the handoff reply.

Return JSON only, with this shape:
{"reply": "string", "handoff": false, "reason": "string"}

Keep reply under 700 characters. Plain sentences. No markdown.
"""


class AINotConfigured(Exception):
    pass


@dataclass(frozen=True)
class AIReply:
    reply: str
    handoff: bool
    reason: str


def requires_human_handoff(text: str) -> bool:
    return bool(_PERSONAL_MEDICAL.search(text or ""))


def select_knowledge(documents: list[KnowledgeBaseDocument], question: str, limit: int = 4) -> list[KnowledgeBaseDocument]:
    tokens = set(re.findall(r"[a-z]{3,}", question.lower()))
    scored: list[tuple[int, KnowledgeBaseDocument]] = []
    for document in documents:
        haystack = f"{document.title} {document.topic} {document.content}".lower()
        score = sum(1 for token in tokens if token in haystack)
        if document.topic in {"clinic", "booking"}:
            score += 1
        scored.append((score, document))
    scored.sort(key=lambda item: item[0], reverse=True)
    chosen = [document for score, document in scored if score > 0][:limit]
    if chosen:
        return chosen
    return [document for document in documents if document.topic in {"clinic", "booking"}][:2]


class GeminiAIService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def generate_reply(
        self,
        db: Session,
        *,
        patient_message: str,
        history: list[tuple[str, str]],
    ) -> AIReply:
        if requires_human_handoff(patient_message):
            return AIReply(reply=HANDOFF_REPLY, handoff=True, reason="personal_medical_request")
        if not self.settings.gemini_configured:
            raise AINotConfigured("GEMINI_API_KEY is not set.")

        documents = (
            db.query(KnowledgeBaseDocument)
            .filter(KnowledgeBaseDocument.is_active.is_(True))
            .all()
        )
        knowledge = select_knowledge(documents, patient_message)
        prompt = _prompt(patient_message, history, knowledge)
        raw = self._call_gemini(prompt)
        return _parse_model_json(raw)

    def _call_gemini(self, prompt: str) -> str:
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:
            raise AINotConfigured("The Gemini client library is not installed.") from exc

        client = genai.Client(api_key=self.settings.gemini_api_key)
        response = client.models.generate_content(
            model=self.settings.gemini_model,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                temperature=0.2,
                response_mime_type="application/json",
            ),
        )
        text = getattr(response, "text", None) or ""
        logger.info("Gemini reply generated")
        return text


def _prompt(
    patient_message: str,
    history: list[tuple[str, str]],
    documents: list[KnowledgeBaseDocument],
) -> str:
    knowledge = "\n\n".join(
        f"## {document.title} ({document.topic})\n{document.content}" for document in documents
    )
    turns = "\n".join(f"{sender}: {content}" for sender, content in history[-8:])
    return (
        f"Knowledge base:\n{knowledge or 'No documents loaded.'}\n\n"
        f"Recent conversation:\n{turns or 'None'}\n\n"
        f"Patient message:\n{patient_message}"
    )


def _parse_model_json(raw: str) -> AIReply:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return AIReply(reply=HANDOFF_REPLY, handoff=True, reason="unparseable_model_response")
    if not isinstance(data, dict):
        return AIReply(reply=HANDOFF_REPLY, handoff=True, reason="unparseable_model_response")
    reply = str(data.get("reply") or "").strip()
    handoff = bool(data.get("handoff"))
    reason = str(data.get("reason") or "")
    if not reply or _UNSAFE_REPLY.search(reply):
        return AIReply(reply=HANDOFF_REPLY, handoff=True, reason="unsafe_or_empty_reply")
    if handoff:
        return AIReply(reply=HANDOFF_REPLY, handoff=True, reason=reason or "model_handoff")
    return AIReply(reply=reply[:1000], handoff=False, reason=reason)
