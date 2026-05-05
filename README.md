# Minimal eBay Account Deletion FastAPI Service

This project exposes the two endpoints you need for eBay Marketplace Account Deletion Notifications:

- `GET /ebay/verify`
- `POST /ebay/verify`
- `POST /ebay/account-deletion`

The service is intentionally small, but includes safe request handling, logging, and local JSONL persistence.

## Environment variables

- `EBAY_VERIFICATION_TOKEN`: required for verification-token validation
- `EBAY_ENDPOINT_URL`: required for eBay challenge hashing and must exactly match the full public HTTPS URL registered in the eBay portal
- `PORT`: optional local port, defaults to `8000`

## Run locally

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
$env:EBAY_VERIFICATION_TOKEN="a8f3d91c7b2e4f6a9c0d3e8f1b7a2c4d"
$env:EBAY_ENDPOINT_URL="https://your-public-host.example.com/ebay/account-deletion"
uvicorn main:app --host 0.0.0.0 --port 8000
```

## Verification behavior

For eBay validation, the service returns JSON in this exact shape:

```json
{
  "challengeResponse": "<sha256(challengeCode + verificationToken + endpointURL)>"
}
```

The `endpointURL` must be the exact HTTPS callback URL saved in the eBay portal. Even a trailing slash mismatch can cause validation to fail.

## Test the verification endpoint

Using the eBay-documented GET challenge flow:

```powershell
curl "http://127.0.0.1:8000/ebay/verify?challenge_code=test-challenge"
```

Testing a POST-based challenge payload:

```powershell
curl -X POST "http://127.0.0.1:8000/ebay/verify" `
  -H "Content-Type: application/json" `
  -d "{\"challengeCode\":\"test-challenge\"}"
```

## Test the account deletion endpoint

```powershell
curl -X POST "http://127.0.0.1:8000/ebay/account-deletion" `
  -H "Content-Type: application/json" `
  -d "{\"metadata\":{\"topic\":\"MARKETPLACE_ACCOUNT_DELETION\"},\"notification\":{\"data\":{\"username\":\"example-user\"}}}"
```

Each POST request is printed to the console and appended to `deletions.log` in JSONL format.

## Deployment note

eBay will only accept a publicly reachable HTTPS endpoint, so deploy this to a host like Render, Railway, Fly.io, or another HTTPS-capable platform before using it with your Production keyset. Do not register `localhost`, an internal IP, or an HTTP URL in the eBay portal.
