"""Provider-agnostic LLM client (Anthropic Messages API or any OpenAI-compatible Chat Completions API)."""
import json
import re
import logging
import requests
from flask import current_app

log = logging.getLogger(__name__)
DEFAULT_MODELS = {"anthropic": "claude-sonnet-5-5", "openai": "gpt-4o-mini"}


class AIError(Exception):
    pass


def provider():
    c = current_app.config
    p = c["AI_PROVIDER"]
    if p == "anthropic" and c["ANTHROPIC_API_KEY"]:
        return "anthropic"
    if p == "openai" and c["OPENAI_API_KEY"]:
        return "openai"
    if not p:
        if c["ANTHROPIC_API_KEY"]:
            return "anthropic"
        if c["OPENAI_API_KEY"]:
            return "openai"
    return None


def model_name():
    p = provider()
    return current_app.config["AI_MODEL"] or DEFAULT_MODELS.get(p, "")


def status():
    p = provider()
    return {"configured": bool(p), "provider": p, "model": model_name() if p else None,
            "mode": "ai" if p else "fallback"}


def complete(system, messages, max_tokens=2500, json_mode=False):
    p = provider()
    if not p:
        raise AIError("AI provider not configured")
    c = current_app.config
    try:
        if p == "anthropic":
            r = requests.post("https://api.anthropic.com/v1/messages", timeout=c["AI_TIMEOUT"],
                              headers={"x-api-key": c["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01",
                                       "content-type": "application/json"},
                              json={"model": model_name(), "max_tokens": max_tokens, "system": system, "messages": messages})
            if r.status_code != 200:
                raise AIError(f"Anthropic API returned {r.status_code}: {r.text[:300]}")
            data = r.json()
            return "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        body = {"model": model_name(), "max_tokens": max_tokens,
                "messages": [{"role": "system", "content": system}] + messages}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        r = requests.post(c["OPENAI_BASE_URL"].rstrip("/") + "/chat/completions", timeout=c["AI_TIMEOUT"],
                          headers={"Authorization": f"Bearer {c['OPENAI_API_KEY']}", "content-type": "application/json"}, json=body)
        if r.status_code != 200:
            raise AIError(f"OpenAI-compatible API returned {r.status_code}: {r.text[:300]}")
        return r.json()["choices"][0]["message"]["content"] or ""
    except requests.RequestException as e:
        raise AIError(f"Network error calling AI provider: {e}")
    except (KeyError, IndexError, ValueError) as e:
        raise AIError(f"Unexpected AI response format: {e}")


def extract_json(text):
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.I)
    try:
        return json.loads(t)
    except ValueError:
        pass
    start = t.find("{")
    end = t.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(t[start:end + 1])
        except ValueError:
            pass
    raise AIError("AI did not return valid JSON")


def complete_json(system, prompt, max_tokens=3000):
    text = complete(system + "\nRespond with a single valid JSON object only - no prose, no markdown fences.",
                    [{"role": "user", "content": prompt}], max_tokens=max_tokens, json_mode=True)
    return extract_json(text)


ALLOWED_IMAGE_TYPES = ("image/jpeg", "image/png", "image/webp", "image/gif")


def complete_vision(system, prompt, image_b64, media_type, max_tokens=2000):
    """Send ONE image plus a text prompt to the configured provider and return the text reply.
    Raises AIError when no provider is configured - callers must not invent results."""
    p = provider()
    if not p:
        raise AIError("AI provider not configured")
    if media_type not in ALLOWED_IMAGE_TYPES:
        raise AIError("Unsupported image type")
    c = current_app.config
    try:
        if p == "anthropic":
            r = requests.post("https://api.anthropic.com/v1/messages", timeout=c["AI_TIMEOUT"],
                              headers={"x-api-key": c["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01",
                                       "content-type": "application/json"},
                              json={"model": model_name(), "max_tokens": max_tokens, "system": system,
                                    "messages": [{"role": "user", "content": [
                                        {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": image_b64}},
                                        {"type": "text", "text": prompt}]}]})
            if r.status_code != 200:
                raise AIError(f"Anthropic API returned {r.status_code}: {r.text[:300]}")
            return "".join(b.get("text", "") for b in r.json().get("content", []) if b.get("type") == "text")
        r = requests.post(c["OPENAI_BASE_URL"].rstrip("/") + "/chat/completions", timeout=c["AI_TIMEOUT"],
                          headers={"Authorization": f"Bearer {c['OPENAI_API_KEY']}", "content-type": "application/json"},
                          json={"model": model_name(), "max_tokens": max_tokens,
                                "messages": [{"role": "system", "content": system},
                                             {"role": "user", "content": [
                                                 {"type": "text", "text": prompt},
                                                 {"type": "image_url", "image_url": {"url": f"data:{media_type};base64,{image_b64}"}}]}]})
        if r.status_code != 200:
            raise AIError(f"OpenAI-compatible API returned {r.status_code}: {r.text[:300]}")
        return r.json()["choices"][0]["message"]["content"] or ""
    except requests.RequestException as e:
        raise AIError(f"Network error calling AI provider: {e}")
    except (KeyError, IndexError, ValueError) as e:
        raise AIError(f"Unexpected AI response format: {e}")
