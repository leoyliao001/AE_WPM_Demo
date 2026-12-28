"""
Migration chatbot API views.

Frontend page: /migration-chatbot
Endpoint: POST /api/migration-chatbot/chat/
"""

import logging

from rest_framework.decorators import api_view
from rest_framework.response import Response

from api.permissions.attributes_access import get_request_email
from api.services import chatbot_service

logger = logging.getLogger(__name__)


@api_view(["POST"])
def chat_message(request):
    email = get_request_email(request)
    if not email:
        return Response({"error": "Sign in required. Missing SSO email."}, status=401)

    question = (request.data.get("question") or "").strip()
    if not question:
        return Response({"error": "question is required"}, status=400)

    history = request.data.get("history") or []
    if not isinstance(history, list):
        history = []

    # Only plain user/assistant text turns are forwarded to the LLM.
    history = [
        {"role": m["role"], "content": m["content"]}
        for m in history
        if isinstance(m, dict) and m.get("role") in {"user", "assistant"} and isinstance(m.get("content"), str)
    ]

    try:
        answer = chatbot_service.answer_question(question, history, email)
        return Response({"answer": answer})
    except Exception:
        logger.exception("Pulse Assistant request failed")
        return Response({"error": "Pulse Assistant could not answer right now. Please try again."}, status=500)
