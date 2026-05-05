import json
import logging
import os
from hashlib import sha256
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


app = FastAPI(title="eBay Account Deletion Notification Service")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("ebay-webhook")

BASE_DIR = Path(__file__).resolve().parent
LOG_FILE = BASE_DIR / "deletions.log"


def get_verification_token() -> str:
    return os.getenv("EBAY_VERIFICATION_TOKEN", "").strip()


def get_endpoint_url() -> str:
    return os.getenv("EBAY_ENDPOINT_URL", "").strip()


def append_jsonl(record: dict[str, Any]) -> None:
    with LOG_FILE.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record, ensure_ascii=True) + "\n")


def extract_challenge_code(payload: Any, request: Request) -> str:
    if isinstance(payload, dict):
        direct_keys = (
            "challenge_code",
            "challengeCode",
            "verificationToken",
        )
        for key in direct_keys:
            value = payload.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()

        nested_locations = (
            payload.get("notification"),
            payload.get("metadata"),
            payload.get("data"),
        )
        for candidate in nested_locations:
            if isinstance(candidate, dict):
                for key in direct_keys:
                    value = candidate.get(key)
                    if isinstance(value, str) and value.strip():
                        return value.strip()

    query_candidates = (
        request.query_params.get("challenge_code"),
        request.query_params.get("challengeCode"),
        request.query_params.get("verificationToken"),
    )
    for value in query_candidates:
        if value and value.strip():
            return value.strip()

    return ""


def build_challenge_response(challenge_code: str) -> JSONResponse:
    verification_token = get_verification_token()
    endpoint_url = get_endpoint_url()

    if not challenge_code:
        return JSONResponse({"error": "Missing challenge code"}, status_code=400)

    if not verification_token:
        logger.error("EBAY_VERIFICATION_TOKEN is not configured")
        return JSONResponse({"error": "Server misconfigured"}, status_code=500)

    if not endpoint_url:
        logger.error("EBAY_ENDPOINT_URL is not configured")
        return JSONResponse({"error": "Server misconfigured"}, status_code=500)

    digest = sha256(f"{challenge_code}{verification_token}{endpoint_url}".encode("utf-8")).hexdigest()
    return JSONResponse({"challengeResponse": digest}, status_code=200)


@app.get("/")
async def healthcheck() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ebay/verify")
async def verify_ebay_webhook_get(request: Request) -> JSONResponse:
    challenge_code = extract_challenge_code(payload=None, request=request)
    return build_challenge_response(challenge_code)


@app.post("/ebay/verify")
async def verify_ebay_webhook_post(request: Request) -> JSONResponse:
    try:
        payload = await request.json()
    except Exception:
        payload = {}

    challenge_code = extract_challenge_code(payload=payload, request=request)
    return build_challenge_response(challenge_code)


@app.post("/ebay/account-deletion")
async def handle_account_deletion(request: Request) -> dict[str, bool]:
    raw_body = await request.body()
    raw_text = raw_body.decode("utf-8", errors="replace")

    try:
        payload = json.loads(raw_text) if raw_text else {}
    except json.JSONDecodeError:
        payload = {"_raw_body": raw_text, "_invalid_json": True}

    if not isinstance(payload, dict):
        payload = {"_payload": payload}

    challenge_code = extract_challenge_code(payload=payload, request=request)
    if challenge_code:
        logger.info("Responding to eBay verification challenge on account deletion endpoint")
        return build_challenge_response(challenge_code)

    record = {
        "received_at": datetime.now(timezone.utc).isoformat(),
        "path": str(request.url.path),
        "headers": dict(request.headers),
        "body": payload,
    }

    try:
        logger.info("eBay account deletion notification: %s", json.dumps(record, ensure_ascii=True))
        append_jsonl(record)
    except Exception:
        logger.exception("Failed to log eBay account deletion notification")

    return {"ok": True}


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error for %s %s", request.method, request.url.path, exc_info=exc)
    return JSONResponse({"ok": True}, status_code=200)
