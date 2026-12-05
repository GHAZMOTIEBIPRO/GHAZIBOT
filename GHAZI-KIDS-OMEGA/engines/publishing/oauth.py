"""Official Google OAuth 2.0 (installed-app flow). Tokens live OUTSIDE the repository, mode 0600.

Scopes are the minimum needed and validated on every load (least privilege):
  youtube.upload            - insert videos
  youtube.readonly          - verify status / read statistics
  yt-analytics.readonly     - read our own channel analytics
"""
from __future__ import annotations

import json
import os
import stat
from pathlib import Path

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]
FORBIDDEN_SCOPES = {"https://www.googleapis.com/auth/youtube", "https://www.googleapis.com/auth/youtube.force-ssl",
                    "https://www.googleapis.com/auth/youtubepartner"}


def token_path() -> Path:
    return Path(os.environ.get("GK_TOKEN_FILE", Path.home() / ".config" / "ghazi-kids" / "token.json"))


def client_secrets_path() -> Path:
    return Path(os.environ.get("GK_CLIENT_SECRETS", Path.home() / ".config" / "ghazi-kids" / "client_secret.json"))


def validate_scopes(granted) -> None:
    granted = set(granted or [])
    extra = granted & FORBIDDEN_SCOPES
    if extra:
        raise PermissionError(f"token carries broader scopes than allowed: {sorted(extra)}")
    missing = set(SCOPES) - granted
    if missing:
        raise PermissionError(f"token is missing scopes: {sorted(missing)}")


def _inside_repo(p: Path) -> bool:
    from engines.common import ROOT
    try:
        p.resolve().relative_to(ROOT.parent.resolve())
        return True
    except ValueError:
        return False


def save_token(creds_json: str, path: Path | None = None) -> Path:
    p = Path(path or token_path())
    if _inside_repo(p):
        raise PermissionError("refusing to store an OAuth token inside the git working tree")
    p.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(creds_json)
    os.chmod(p, stat.S_IRUSR | stat.S_IWUSR)
    return p


def load_credentials():
    """Returns refreshed google.oauth2 Credentials, or raises with the next step to take."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    p = token_path()
    if not p.exists():
        raise FileNotFoundError(f"no token at {p}: run `python studio.py auth` on your own computer")
    if p.stat().st_mode & 0o077:
        raise PermissionError(f"{p} is readable by others; chmod 600 it")
    creds = Credentials.from_authorized_user_info(json.loads(p.read_text()), SCOPES)
    validate_scopes(creds.scopes)
    if not creds.valid and creds.refresh_token:
        creds.refresh(Request())  # refresh-token management
        save_token(creds.to_json(), p)
    return creds


def run_local_flow() -> dict:
    """Opens Google's consent page in the owner's browser. Claude never sees the password."""
    from google_auth_oauthlib.flow import InstalledAppFlow
    cs = client_secrets_path()
    if not cs.exists():
        return {"ok": False, "next": f"Create an OAuth client (Desktop app) in Google Cloud Console, enable "
                                     f"YouTube Data API v3 + YouTube Analytics API, save the JSON to {cs}"}
    flow = InstalledAppFlow.from_client_secrets_file(str(cs), SCOPES)
    creds = flow.run_local_server(port=0, prompt="consent", access_type="offline")
    validate_scopes(creds.scopes)
    p = save_token(creds.to_json())
    return {"ok": True, "token_file": str(p), "scopes": SCOPES}
