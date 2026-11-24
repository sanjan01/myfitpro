"""Automatic Gemini model fallback.

Google sometimes answers "503 Service Unavailable" (model overloaded) or "429"
(quota for one model used up). Every AI feature in the app calls Gemini through
urllib.request.urlopen with the "gemini-flash-latest" model, so this wraps that
function once: if Google returns one of those errors, the same request is sent
again to the next model in FALLBACK_MODELS. Only Gemini requests are touched.
"""
import urllib.error
import urllib.request

PRIMARY = "gemini-flash-latest"
FALLBACK_MODELS = ["gemini-3.8-flash", "gemini-flash-lite-latest"]  # 2.5-flash is closed to new keys
RETRY_CODES = {404, 429, 500, 502, 503, 504}

_original_urlopen = urllib.request.urlopen


def _with_model(req, model):
    new = urllib.request.Request(
        req.full_url.replace(f"/models/{PRIMARY}:", f"/models/{model}:"),
        data=req.data, headers=dict(req.header_items()), method=req.get_method())
    return new


def _urlopen(req, *args, **kwargs):
    url = getattr(req, "full_url", req if isinstance(req, str) else "")
    is_gemini = ("generativelanguage.googleapis.com" in url and f"/models/{PRIMARY}:" in url
                 and not getattr(req, "_no_fallback", False))
    if not is_gemini:
        return _original_urlopen(req, *args, **kwargs)
    try:
        return _original_urlopen(req, *args, **kwargs)
    except urllib.error.HTTPError as first:
        if first.code not in RETRY_CODES:
            raise
        last = first
        for model in FALLBACK_MODELS:
            try:
                return _original_urlopen(_with_model(req, model), *args, **kwargs)
            except urllib.error.HTTPError as e:
                last = e
                if e.code not in RETRY_CODES:
                    break
        raise last


if getattr(urllib.request.urlopen, "__name__", "") != "_urlopen":
    urllib.request.urlopen = _urlopen
