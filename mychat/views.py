from django.shortcuts import render
from django.http import JsonResponse
from .forms import ChatForm
from openai import OpenAI
import markdown
import bleach
from django.utils.safestring import mark_safe
import json
import logging

logger = logging.getLogger(__name__)

ALLOWED_TAGS = {
    "p", "br",
    "strong", "b", "em", "i", "del",
    "blockquote",
    "ul", "ol", "li",
    "pre", "code",
    "h1", "h2", "h3", "h4", "h5", "h6",
    "a",
    "table", "thead", "tbody", "tfoot",
    "tr", "th", "td",
    # Required for pymdownx.arithmatex/MathJax wrappers:
    "span", "div",
}

ALLOWED_ATTRIBUTES = {
    "a": ["href", "title"],
    "code": ["class"],
    "span": ["class"],
    "div": ["class"],
    "th": ["align"],
    "td": ["align"],
}

ALLOWED_PROTOCOLS = {"http", "https", "mailto"}

BASE_INSTRUCTIONS = """
You are a helpful assistant.

Return the answer as valid Markdown.

For every code block:
- Put a blank line before the opening fence.
- Put the opening fence on its own line.
- Include the language after the opening fence, for example: ```php
- Start the code on the next line.
- Put the closing fence on its own line.
- Never place a Markdown fence on the same line as prose or code.
"""

def markdown_to_safe_html(value):
    md = markdown.Markdown(
        extensions=[
            "fenced_code",
            "tables",
            "pymdownx.arithmatex",
        ],
        extension_configs={
            "pymdownx.arithmatex": {
                "generic": True,
            }
        },
    )

    converted_html = md.convert(value or "")

    sanitized_html = bleach.clean(
        converted_html,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        protocols=ALLOWED_PROTOCOLS,
        strip=True,
        strip_comments=True,
    )

    # Only mark it safe after Bleach has sanitized it.
    return mark_safe(sanitized_html)

# Create your views here.
def index(request):
    if (
        request.method == "POST"
        and request.headers.get("x-requested-with") == "XMLHttpRequest"
        and "history" in request.POST
    ):
        try:
            history = json.loads(request.POST["history"])
        except (json.JSONDecodeError, TypeError):
            return JsonResponse({"error": "Invalid conversation history."}, status=400)

        if (
            not isinstance(history, list)
            or len(history) < 3
            or len(history) % 2 == 0
            or any(
                not isinstance(message, dict)
                or message.get("role") != ("user" if index % 2 == 0 else "assistant")
                or not isinstance(message.get("content"), str)
                or not message["content"].strip()
                for index, message in enumerate(history)
            )
        ):
            return JsonResponse({"error": "Invalid conversation history."}, status=400)

        form = ChatForm({"model": request.POST.get("model"), "question": history[-1]["content"]}, request=request)
        if not form.is_valid():
            return JsonResponse({"error": "Please check your question and model selection."}, status=400)

        model = form.cleaned_data["model"]

        try:
            client = OpenAI()
            response = client.responses.create(
                model=model,
                instructions=BASE_INSTRUCTIONS,
                input=[{"role": message["role"], "content": message["content"]} for message in history],
            )
            answer = markdown_to_safe_html(response.output_text)
            return JsonResponse({
                "answer": str(answer),
                "answer_text": response.output_text,
                "model": model,
            })
        except Exception:
            logger.exception("Error while processing the follow-up request")
            return JsonResponse(
                {"error": "An error occurred while processing your follow-up."},
                status=500,
            )

    form = ChatForm(request.POST or None, request=request)
    if request.method == "POST" and form.is_valid():
        model=form.cleaned_data['model']
        try:
            client = OpenAI()
            response = client.responses.create(
                            model=model,
                            instructions=BASE_INSTRUCTIONS,
                            input=form.cleaned_data['question'],
                        )
            answer = markdown_to_safe_html(response.output_text)
            if request.headers.get("x-requested-with") == "XMLHttpRequest":
                return JsonResponse({
                    "answer": str(answer),
                    "answer_text": response.output_text,
                    "model": model,
                })
            return render(request, "mychat/index.html", {
                "form": form,
                "answer": answer,
                "model": model,
                "answer_text": response.output_text,
            })  
        except Exception:
            logger.exception("Error while processing the request")
            if request.headers.get("x-requested-with") == "XMLHttpRequest":
                return JsonResponse(
                    {"error": "An error occurred while processing your request."},
                    status=500,
                )
            return render(
                request,
                "mychat/index.html",
                {
                    "form": form,
                    "error": "An error occurred while processing your request.",
                },
                status=500,
            )

    if request.method == "POST" and request.headers.get("x-requested-with") == "XMLHttpRequest":
        return JsonResponse({"errors": form.errors.get_json_data()}, status=400)

    return render(request, "mychat/index.html", {
        "form": form
    })
    
