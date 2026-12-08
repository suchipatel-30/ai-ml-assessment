import json

from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .logic import analyze


def index(request):
    text = request.POST.get("text", "") if request.method == "POST" else ""
    result = analyze(text) if text.strip() else None
    error = "Please enter non-whitespace text." if request.method == "POST" and result is None else None
    return render(request, "analyzer/index.html",
                  {"text": text, "result": json.dumps(result, indent=2) if result else None,
                   "error": error})


@csrf_exempt            # JSON API for non-browser clients; use token auth in production
@require_POST
def api_analyze(request):
    try:
        text = json.loads(request.body or "{}").get("text", "")
    except json.JSONDecodeError:
        return JsonResponse({"error": "invalid JSON"}, status=400)
    if not isinstance(text, str) or not text.strip():
        return JsonResponse({"error": "'text' is required"}, status=400)
    return JsonResponse(analyze(text))


@require_GET
def health(request):
    return JsonResponse({"status": "ok"})
