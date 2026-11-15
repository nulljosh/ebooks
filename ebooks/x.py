"""Tiny X API client using only the standard library.

Uses OAuth 2.0 (X retires OAuth 1.0a on Jan 31, 2027).
- Access tokens last 2 hours.
- Refresh tokens are single-use: every refresh returns a NEW one, and the old one dies.
  So whatever runs the bot has to save the new refresh token each time.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

AUTH_URL = "https://x.com/i/oauth2/authorize"
TOKEN_URL = "https://api.x.com/2/oauth2/token"
TWEET_URL = "https://api.x.com/2/tweets"
SCOPES = "tweet.read tweet.write users.read offline.access"
DEFAULT_REDIRECT = "http://127.0.0.1:8765/callback"
TOKENS = Path(os.environ.get("EBOOKS_TOKENS", ".tokens.json"))
REFRESH_OUT = Path(".refresh_token")  # the workflow saves this back to GitHub secrets

HINTS = {
    401: "Login expired or invalid. Run `python -m ebooks auth` again.",
    402: "Out of X API credits. Add some at console.x.com → Billing.",
    403: "Your X app isn't allowed to post. Set it to 'Read and write', then run `python -m ebooks auth` again.",
    429: "Rate limited. Wait a bit.",
}


class XError(RuntimeError):
    def __init__(self, status: int, body: str):
        hint = HINTS.get(status, "")
        if status == 400 and "invalid_request" in body:
            hint = ("Refresh token already used or expired. Run `python -m ebooks auth` again "
                    "and update the X_REFRESH_TOKEN secret.")
        super().__init__(f"X API error {status}: {body[:300]}\n→ {hint}".rstrip("\n→ "))
        self.status = status


# ---- PKCE ---------------------------------------------------------------------------
def b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)[:128]
    return verifier, challenge_for(verifier)


def challenge_for(verifier: str) -> str:
    return b64url(hashlib.sha256(verifier.encode()).digest())


def authorize_url(client_id: str, redirect_uri: str, state: str, challenge: str) -> str:
    q = {
        "response_type": "code", "client_id": client_id, "redirect_uri": redirect_uri,
        "scope": SCOPES, "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
    }
    return AUTH_URL + "?" + urllib.parse.urlencode(q, quote_via=urllib.parse.quote)


def parse_redirect(url: str, expected_state: str) -> str:
    q = urllib.parse.parse_qs(urllib.parse.urlparse(url.strip()).query)
    if "error" in q:
        raise SystemExit(f"X said: {q['error'][0]}")
    if q.get("state", [""])[0] != expected_state:
        raise SystemExit("State mismatch. Copy the whole URL from the address bar and try again.")
    if "code" not in q:
        raise SystemExit("No ?code= in that URL. Copy the whole URL from the address bar.")
    return q["code"][0]


# ---- HTTP -----------------------------------------------------------------------------
def _request(url: str, data: bytes, headers: dict) -> dict:
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        raise XError(e.code, e.read().decode(errors="replace")) from None


def _token_call(client_id: str, client_secret: str, form: dict) -> dict:
    basic = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
    return _request(TOKEN_URL, urllib.parse.urlencode(form).encode(), {
        "Content-Type": "application/x-www-form-urlencoded",
        "Authorization": f"Basic {basic}",
    })


def exchange_code(client_id, client_secret, code, redirect_uri, verifier) -> dict:
    return _token_call(client_id, client_secret, {
        "grant_type": "authorization_code", "code": code,
        "redirect_uri": redirect_uri, "code_verifier": verifier,
    })


def refresh(client_id, client_secret, refresh_token) -> dict:
    return _token_call(client_id, client_secret, {
        "grant_type": "refresh_token", "refresh_token": refresh_token,
    })


def post_tweet(access_token: str, text: str) -> dict:
    return _request(TWEET_URL, json.dumps({"text": text}).encode(), {
        "Content-Type": "application/json", "Authorization": f"Bearer {access_token}",
    })


# ---- token storage ----------------------------------------------------------------------
def save_tokens(tok: dict, path: Path = TOKENS) -> dict:
    tok = dict(tok, expires_at=time.time() + int(tok.get("expires_in", 7200)) - 60)
    path.write_text(json.dumps(tok))
    path.chmod(0o600)
    if tok.get("refresh_token"):
        REFRESH_OUT.write_text(tok["refresh_token"])
        REFRESH_OUT.chmod(0o600)
    if os.environ.get("GITHUB_ACTIONS"):  # hide secrets from Actions logs
        for k in ("access_token", "refresh_token"):
            if tok.get(k):
                print(f"::add-mask::{tok[k]}")
    return tok


def load_tokens(path: Path = TOKENS) -> dict | None:
    return json.loads(path.read_text()) if path.exists() else None
