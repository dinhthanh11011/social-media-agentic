"""Generated pictures, only with a Gemini key."""
import base64

import httpx

from ...secrets import get_secret

MODEL = "gemini-2.5-flash-image"
USD_PER_IMAGE = 0.039
STYLE = ("Photorealistic editorial photograph, natural light, one clear subject in the centre, calm background, "
         "no text, no logos, no recognisable people. Subject: ")


def available() -> bool:
    return bool(get_secret("gemini_api_key"))


async def generate(http: httpx.AsyncClient, subject: str) -> bytes | None:
    r = await http.post(f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent", timeout=120,
                        headers={"x-goog-api-key": get_secret("gemini_api_key") or ""},
                        json={"contents": [{"parts": [{"text": STYLE + subject}]}],
                              "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": "9:16"}}})
    r.raise_for_status()
    for c in r.json().get("candidates", []):
        for part in c.get("content", {}).get("parts", []):
            if "inlineData" in part:
                return base64.b64decode(part["inlineData"]["data"])
    return None
