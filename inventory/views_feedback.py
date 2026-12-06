import json

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from .services.feedback_service import (
    consume_feedback_rate_limit,
    is_feedback_rate_limited,
    submit_subscriber_feedback,
    validate_feedback_input,
)


@login_required
@require_POST
def submit_feedback_view(request):
    """
    Accept authenticated SaaS subscriber feedback via JSON or POST form, persist to
    SubscriberFeedback first, and dispatch best-effort email to SAAS_SUPPORT_EMAIL.
    """
    if not bool(getattr(settings, "IS_SAAS_MODE", False)):
        return JsonResponse({"ok": False, "error": _("Not available.")}, status=404)

    if is_feedback_rate_limited(request.user.pk):
        return JsonResponse(
            {
                "ok": False,
                "error": _("You have sent several feedback reports recently. Please try again in a few minutes."),
            },
            status=429,
        )

    content_type = (request.content_type or "").lower()
    if content_type.startswith("application/json"):
        try:
            payload = json.loads(request.body.decode("utf-8") or "{}")
        except (UnicodeDecodeError, json.JSONDecodeError):
            return JsonResponse({"ok": False, "error": _("Invalid request payload.")}, status=400)
        if not isinstance(payload, dict):
            return JsonResponse({"ok": False, "error": _("Invalid request payload.")}, status=400)
    else:
        payload = request.POST

    try:
        cleaned_category, cleaned_message = validate_feedback_input(
            payload.get("category", ""),
            payload.get("message", ""),
        )
    except ValidationError as exc:
        return JsonResponse({"ok": False, "error": exc.messages[0]}, status=400)

    if not consume_feedback_rate_limit(request.user.pk):
        return JsonResponse(
            {
                "ok": False,
                "error": _("You have sent several feedback reports recently. Please try again in a few minutes."),
            },
            status=429,
        )

    feedback = submit_subscriber_feedback(
        request=request,
        category=cleaned_category,
        message=cleaned_message,
        page_url=payload.get("page_url", ""),
        viewport=payload.get("viewport", ""),
    )

    return JsonResponse(
        {
            "ok": True,
            "id": feedback.pk,
            "message": _("Thanks! Your feedback was sent to our support team."),
        },
        status=201,
    )
