"""YouTube publisher — OFFLINE CODE ONLY this cycle (Phase 2 preparation).

No browser launch, no API call, no account request happens now. This module
defines the exact two production paths and the offline mocks used by tests:

1. YouTubeDataApiUploader — official YouTube Data API v3
   (videos.insert + videos.list for readback/reconcile). Active ONLY when a
   real config file exists at config/youtube.json (not present today).
2. YouTubeBrowserAdapter — thin contract over the EXISTING logged-in
   BrowserOS window (YouTube Studio upload UI). Defines the helper calls
   the adapter will make; the real BrowserOS binding is wired later after
   the owner's browser hold is released. No browser call is made now.

Both paths enforce BEFORE ANY WRITE:
- account email == node0datasystems2@gmail.com
- channel id    == UCdFfkbZYxzvMoYZ6XVuMUig
Mismatch -> AccountMismatchError (fail closed, zero writes).

Visibility rule: a job only counts as published when readback() confirms
the Public URL. Fake/mock URLs are test-only and stamped kind='fake'.
"""
import json
import os
from urllib import request as urllib_request
from urllib import error as urllib_error
from urllib import parse as urllib_parse

APPROVED_ACCOUNT_EMAIL = "node0datasystems2@gmail.com"  # owner of the Fappy Bro channel (browser authuser=1, re-login 12-14)
APPROVED_CHANNEL_ID = "UCdFfkbZYxzvMoYZ6XVuMUig"
APPROVED_CHANNEL_NAME_HINT = "Fappy Bro"
AUTHUSER = 0  # 12-16: default account owns the Fappy Bro channel; authuser=1 now lands on an account that 404s it

CONFIG_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "config", "youtube.json"
)


class NotConfiguredError(RuntimeError):
    """No real YouTube credentials/config present. Production must fail
    closed here — never fall back to a fake uploader."""


class AccountMismatchError(RuntimeError):
    """Destination account/channel is NOT the approved one. Refuse write."""


class HumanInterventionError(RuntimeError):
    """CAPTCHA / 2FA / consent wall. Safe stopping point; record blocker."""


def load_youtube_config(path: str | None = None) -> dict | None:
    """Return config dict if a real config exists, else None.

    Expected config shape (secrets stay in the file, never in code/logs):
      {
        "account_email": "node0datasystems2@gmail.com",
        "channel_id": "UCdFfkbZYxzvMoYZ6XVuMUig",
        "api": {"client_id": "...", "client_secret_ref": "env:YT_CLIENT_SECRET",
                "refresh_token_ref": "env:YT_REFRESH_TOKEN"},
        "browser_helper": false
      }
    """
    p = path or os.environ.get("YOUTUBE_CONFIG_PATH") or CONFIG_PATH
    if not os.path.isfile(p):
        return None
    try:
        with open(p, "r", encoding="utf-8") as f:
            cfg = json.load(f)
    except Exception:
        return None
    if not isinstance(cfg, dict):
        return None
    # Validate the approved identity is pinned in the config itself.
    if cfg.get("account_email") != APPROVED_ACCOUNT_EMAIL:
        return None
    if cfg.get("channel_id") != APPROVED_CHANNEL_ID:
        return None
    return cfg


def _check_identity(cfg_or_session: dict):
    """Refuse any write unless the destination reports the approved account."""
    email = cfg_or_session.get("account_email") or cfg_or_session.get("email")
    channel = cfg_or_session.get("channel_id") or cfg_or_session.get("channelId")
    if email != APPROVED_ACCOUNT_EMAIL or channel != APPROVED_CHANNEL_ID:
        raise AccountMismatchError(
            f"refusing write: destination identity email={email!r} channel={channel!r} "
            f"!= approved {APPROVED_ACCOUNT_EMAIL} / {APPROVED_CHANNEL_ID}"
        )


# ---------------------------------------------------------------------------
# Path 1: official YouTube Data API v3 (stdlib urllib only)
# ---------------------------------------------------------------------------

class YouTubeDataApiUploader:
    """Official YouTube Data API v3 (stdlib urllib only; `http` injectable
    for offline tests).

    Auth (one of, in precedence order):
      1. api.oauth: client_id + client_secret_ref + refresh_token_ref
         (env var names, not raw secrets) -> OAuth refresh on first use,
         token cached in-process.
      2. api.api_key: simple API key for readback/reconcile queries.
    The real network calls happen ONLY here and ONLY when configured.
    """
    kind = "real"

    def __init__(self, cfg: dict | None = None, http=None):
        self.cfg = cfg or load_youtube_config()
        if self.cfg is None:
            raise NotConfiguredError(
                "YouTube Data API not configured (config/youtube.json missing); "
                "production fails closed"
            )
        _check_identity(self.cfg)
        api = self.cfg.get("api", {}) or {}
        self.api_key = api.get("api_key")
        self.oauth = api.get("oauth") or None
        if not self.api_key and not self.oauth:
            raise NotConfiguredError(
                "YouTube config has neither api_key nor oauth credentials; "
                "production fails closed (never guess an auth path)"
            )
        self._access_token: str | None = None
        self.http = http or self._default_http

    # ------------------------------------------------------------- auth

    def _refresh_oauth_token(self) -> str:
        """POST to the OAuth token endpoint (stdlib http only, injectable)."""
        import base64
        client_id = self.oauth.get("client_id", "")
        secret_ref = self.oauth.get("client_secret_ref", "")
        refresh_ref = self.oauth.get("refresh_token_ref", "")
        # refs are env-var names; secrets never live in config/code/logs.
        client_secret = os.environ.get(secret_ref, "")
        refresh_token = os.environ.get(refresh_ref, "")
        if not (client_id and client_secret and refresh_token):
            raise NotConfiguredError(
                "OAuth refresh requires env vars for client_secret/refresh_token "
                f"(got refs: client_secret_ref={secret_ref!r}, refresh_token_ref={refresh_ref!r})")
        body = base64.urlsafe_b64encode(
            f"{client_id}:{client_secret}".encode("utf-8")).decode("ascii").rstrip("=")
        url = "https://oauth2.googleapis.com/token"
        headers = {
            "Authorization": f"Basic {body}",
            "Content-Type": "application/x-www-form-urlencoded",
        }
        import urllib.parse
        data = urllib.parse.urlencode({
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        }).encode("utf-8")
        doc = self.http(url, data=data, method="POST", headers=headers)
        token = doc.get("access_token")
        if not token:
            raise NotConfiguredError(f"OAuth token response missing access_token: {doc!r}"[:300])
        self._access_token = token
        return token

    def _auth_header(self) -> str:
        if self.oauth:
            return f"Bearer {self._access_token or self._refresh_oauth_token()}"
        return f"Bearer {self.api_key}"

    # ------------------------------------------------------------- http

    @staticmethod
    def _default_http(url: str, data: bytes | None = None, method: str | None = None,
                      headers: dict | None = None, timeout: float = 60.0) -> dict:
        from .api_transport import safe_request
        return safe_request(url, data=data, method=method, headers=headers, timeout=timeout)

    # ------------------------------------------------------------- upload

    def upload(self, video_path: str, title: str, description: str,
               language: str, destination: str) -> dict:
        """Multipart resumable-style videos.insert. Sends the REAL file
        bytes — never a placeholder. Real network call happens ONLY here,
        only when configured. Offline tests inject a fake `http`.
        """
        if not os.path.isfile(video_path):
            return {"status": "error", "error": f"file not found: {video_path}",
                    "public_url": None}
        with open(video_path, "rb") as f:
            video_bytes = f.read()

        boundary = "------------ VIDEO_PIPELINE_BOUNDARY"
        json_part = json.dumps({
            "snippet": {
                "title": title,
                "description": description,
                "tags": [language],
                "categoryId": "22",
            },
            "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False},
        }).encode("utf-8")
        body = (
            f"--{boundary}\r\n"
            f"Content-Type: application/json; charset=UTF-8\r\n"
            f"Content-Length: {len(json_part)}\r\n"
            f"\r\n"
        ).encode("utf-8") + json_part + (
            f"\r\n--{boundary}\r\n"
            f"Content-Type: video/mp4\r\n"
            f"Content-Length: {len(video_bytes)}\r\n"
            f"\r\n"
        ).encode("utf-8") + video_bytes + (
            f"\r\n--{boundary}--\r\n"
        ).encode("utf-8")

        url = ("https://www.googleapis.com/upload/youtube/v3/videos"
               "?part=snippet,status&uploadType=multipart")
        headers = {
            "Authorization": self._auth_header(),
            "Content-Type": f'multipart/related; boundary="{boundary}"',
        }
        try:
            doc = self.http(url, data=body, method="POST", headers=headers)
        except urllib_error.HTTPError as e:
            return {"status": "error", "error": f"youtube api http {e.code}",
                    "public_url": None}
        vid = (doc.get("id") or "")
        if not vid:
            return {"status": "error", "error": "youtube api returned no video id",
                    "public_url": None}
        url_out = f"https://www.youtube.com/watch?v={vid}"
        return {"status": "success", "public_url": url_out,
                "receipt": {"video_id": vid, "channel_id": APPROVED_CHANNEL_ID,
                            "via": "youtube-data-api-v3"}}

    def readback(self, public_url: str) -> bool:
        vid = public_url.rsplit("v=", 1)[-1] if "v=" in public_url else ""
        if not vid:
            return False
        url = f"https://www.googleapis.com/youtube/v3/videos?part=status&id={vid}"
        headers = {"Authorization": self._auth_header()} if self.oauth else None
        if not headers:
            url += f"&key={self.api_key or ''}"
        try:
            doc = self.http(url, headers=headers)
        except Exception:
            return False
        items = doc.get("items", [])
        if not items:
            return False
        st = items[0].get("status", {})
        # Only count when the destination itself says the video is public.
        return st.get("privacyStatus") == "public"

    def reconcile(self, job: dict, last_public_url: str | None = None) -> dict:
        """Does the destination already have this upload? Distinguish
        exists / not_found / unknown BEFORE any retry."""
        # Candidate video id from the job's stored receipt, if any.
        receipt = {}
        try:
            receipt = json.loads(job.get("receipt") or "{}")
        except Exception:
            receipt = {}
        vid = receipt.get("video_id") or (
            last_public_url.rsplit("v=", 1)[-1] if last_public_url and "v=" in last_public_url else ""
        )
        if not vid:
            return {"exists": None, "detail": "no video id on record; cannot reconcile"}
        url = f"https://www.googleapis.com/youtube/v3/videos?part=status&id={vid}"
        headers = {"Authorization": self._auth_header()} if self.oauth else None
        if not headers:
            url += f"&key={self.api_key or ''}"
        try:
            doc = self.http(url, headers=headers)
        except Exception as e:
            return {"exists": None, "detail": f"reconcile http error: {e}"}
        items = doc.get("items", [])
        if items:
            return {"exists": True, "detail": f"video {vid} present at destination"}
        return {"exists": False, "detail": f"video {vid} NOT found at destination"}


# ---------------------------------------------------------------------------
# Path 2: existing logged-in BrowserOS helper contract (no launch now)
# ---------------------------------------------------------------------------

class BrowserHelper:
    """Contract for the EXISTING logged-in BrowserOS window (MCP tools:
    navigate / snapshot / act / fill_input / read). Implementations must be
    injected; nothing here opens a browser or tab by itself."""

    def open_studio_upload(self):
        raise NotImplementedError

    def set_fields(self, title: str, description: str, language: str):
        raise NotImplementedError

    def select_file(self, video_path: str):
        raise NotImplementedError

    def click_publish(self):
        raise NotImplementedError

    def wait_for_url(self, timeout_s: float = 300.0) -> str | None:
        raise NotImplementedError

    def readback(self, public_url: str) -> bool:
        raise NotImplementedError

    def detect_captcha(self) -> bool:
        raise NotImplementedError

    def current_identity(self) -> dict:
        """Return {"account_email": ..., "channel_id": ...} from the live
        session; the adapter refuses any write unless it matches approved."""
        raise NotImplementedError


class YouTubeBrowserAdapter:
    kind = "real"
    # Drives the existing logged-in BrowserOS window: the worker refuses
    # this adapter while the browser-incident owner hold is active.
    uses_browser = True

    def __init__(self, helper: BrowserHelper | None = None):
        self.helper = helper  # None == no helper configured -> fail closed

    def _require_helper(self):
        if self.helper is None:
            raise NotConfiguredError(
                "no BrowserOS helper configured; production fails closed"
            )
        ident = self.helper.current_identity()
        _check_identity(ident)

    def upload(self, video_path: str, title: str, description: str,
               language: str, destination: str) -> dict:
        self._require_helper()
        if destination != "youtube":
            return {"status": "error",
                    "error": f"browser adapter got destination={destination}",
                    "public_url": None}
        if not os.path.isfile(video_path):
            return {"status": "error", "error": f"file not found: {video_path}",
                    "public_url": None}
        draft_url = None
        attach_started = False
        intended_title = title[:100].strip()

        def capture_draft():
            capture = getattr(self.helper, "draft_url", None)
            if callable(capture):
                try:
                    return capture()
                except Exception:
                    pass  # An unreadable dialog never makes a retry safe.
            return None

        def uncertain(reason):
            result = {"status": "ambiguous", "error": reason, "public_url": None}
            if attach_started:
                # The file can have landed before select_file finishes waiting
                # for Details, or Studio can expose its exact link only later.
                result["receipt"] = {"via": "browseros-studio", "url": draft_url or capture_draft(),
                                     "title": intended_title, "status": "unverified",
                                     "no_reattach": True}
            return result

        try:
            self.helper.open_studio_upload()
            if self.helper.detect_captcha():
                return uncertain("CAPTCHA/2FA wall: human intervention required")
            attach_started = True
            self.helper.select_file(video_path)
            draft_url = capture_draft()
            self.helper.set_fields(title, description, language)
            self.helper.click_publish()
            url = self.helper.wait_for_url()
        except Exception as e:
            return uncertain(f"upload exception: {e}")
        if not url:
            return uncertain("no URL after publish click; outcome unknown")
        return {"status": "success", "public_url": url,
                "receipt": {"via": "browseros-studio", "url": url, "title": intended_title,
                            "no_reattach": True}}

    def readback(self, public_url: str) -> bool:
        if self.helper is None:
            raise NotConfiguredError("no BrowserOS helper configured")
        _check_identity(self.helper.current_identity())
        return self.helper.readback(public_url)

    def reconcile(self, job: dict, last_public_url: str | None = None) -> dict:
        if self.helper is None:
            return {"exists": None, "detail": "no helper; cannot reconcile"}
        self._require_helper()
        try:
            blob = job.get("receipt") or "{}"
            receipt = blob if isinstance(blob, dict) else json.loads(blob)
        except (TypeError, ValueError):
            receipt = {}
        url = receipt.get("url") or last_public_url
        if url and urllib_parse.urlsplit(url).hostname in {"youtu.be", "youtube.com", "www.youtube.com"}:
            if isinstance(receipt.get("title"), str) and receipt["title"].strip():
                self.helper.last_title = receipt["title"][:100].strip()
            if self.helper.readback(url):
                return {"exists": True, "url": url, "detail": "exact video verified Public and Published"}
            return {"exists": None, "detail": "existing YouTube video not yet verified public; do not re-upload"}
        return {"exists": None, "detail": "no exact YouTube video ID; reconcile Studio drafts before retrying"}


class MockBrowserHelper(BrowserHelper):
    """Offline fixture: deterministic Studio session. NO browser, NO network."""

    def __init__(self, mode: str = "success",
                 identity: dict | None = None):
        self.mode = mode
        self.identity = identity or {
            "account_email": APPROVED_ACCOUNT_EMAIL,
            "channel_id": APPROVED_CHANNEL_ID,
        }
        self.published = []
        self.calls = []

    def open_studio_upload(self):
        self.calls.append("open_studio_upload")

    def set_fields(self, title, description, language):
        self.calls.append(("set_fields", title, language))

    def select_file(self, video_path):
        self.calls.append(("select_file", video_path))

    def click_publish(self):
        self.calls.append("click_publish")
        if self.mode == "captcha":
            raise HumanInterventionError("mock CAPTCHA wall")
        if self.mode == "ambiguous":
            raise RuntimeError("mock: connection dropped after publish click")

    def wait_for_url(self, timeout_s=300.0):
        if self.mode == "success":
            url = f"https://www.youtube.com/watch?v=mock_br_{len(self.published):03d}"
            self.published.append(url)
            return url
        return None

    def readback(self, public_url):
        return public_url in self.published

    def detect_captcha(self):
        return self.mode == "captcha"

    def current_identity(self):
        return dict(self.identity)

    def lookup_by_title(self, title):
        if self.mode == "ambiguous":
            return True  # destination truth: it DID land
        return bool(self.published)


def build_youtube_uploader():
    """Production selection: API if configured, else BrowserOS helper if a
    helper is actually wired, else None (caller fails closed). Never returns
    a fake uploader."""
    cfg = load_youtube_config()
    if cfg and cfg.get("api"):
        try:
            return YouTubeDataApiUploader(cfg)
        except NotConfiguredError:
            pass
    if cfg and cfg.get("browser_helper"):
        # Real adapter over the EXISTING logged-in BrowserOS Studio tab
        # (owner 2026-11-18: publish the HR Karen Pass videos start to finish).
        from .youtube_browser_helper import BrowserOSStudioHelper
        try:
            return YouTubeBrowserAdapter(BrowserOSStudioHelper())
        except Exception:
            return None
    return None
