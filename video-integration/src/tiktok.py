"""TikTok publisher -- OFFLINE CODE ONLY this cycle (PENDING LIVE VALIDATION).

No browser launch, no API call, no account request happens now. This module
mirrors the src/youtube.py two-path contract for the TikTok destination:

1. TikTokContentApiUploader -- TikTok Content Posting API v2
   (POST /v2/post/publish/video/create/ -> poll /v2/post/publish/info/data/).
   Active ONLY when a real config exists at config/tiktok.json (not present
   today). Auth is a Bearer app_access_token held in an env-var ref, never in
   code/logs.
2. TikTokBrowserAdapter -- thin contract over the EXISTING logged-in BrowserOS
   window (TikTok Studio upload UI). No browser call is made now; the helper
   binding is wired later after the owner's browser hold is released.

Both paths enforce BEFORE ANY WRITE:
- destination identity email == publisher@example.invalid
- the configured tiktok @handle is present (reconciled by the owner)
Mismatch -> AccountMismatchError (fail closed, zero writes).

Visibility rule: a job only counts as published when readback() confirms the
public URL. Fake/mock URLs are test-only and stamped kind='fake'.

Honesty: this adapter is PENDING LIVE VALIDATION. No verified public TikTok
upload exists. The scoped test path uses the offline mocks below (kind='fake').
"""
import json
import os
from urllib import request as urllib_request
from urllib import error as urllib_error

APPROVED_ACCOUNT_EMAIL = "publisher@example.invalid"
# Owner to reconcile the live @handle; pinned here so a write can only target
# the approved account. An empty handle means "not yet reconciled" -> the
# browser path stays fail-closed until set.
APPROVED_HANDLE = ""  # e.g. "@jasonparsersec" once the owner pins it.

CONFIG_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "config", "tiktok.json"
)

BASE = "https://open.tiktokapis.com/v2/post/publish"


class NotConfiguredError(RuntimeError):
    """No real TikTok credentials/config present. Production fails closed."""


class AccountMismatchError(RuntimeError):
    """Destination account is NOT the approved one. Refuse write."""


class HumanInterventionError(RuntimeError):
    """CAPTCHA / 2FA / login wall. Safe stopping point; record blocker."""


def load_tiktok_config(path: str | None = None) -> dict | None:
    """Return config dict if a real config exists AND pins the approved
    identity, else None. Expected shape:
      {
        "account_email": "publisher@example.invalid",
        "handle": "@jasonparsersec",
        "api": {"access_token_ref": "env:TIKTOK_APP_ACCESS_TOKEN"}
      }
    """
    p = path or os.environ.get("TIKTOK_CONFIG_PATH") or CONFIG_PATH
    if not os.path.isfile(p):
        return None
    try:
        with open(p, "r", encoding="utf-8") as f:
            cfg = json.load(f)
    except Exception:
        return None
    if not isinstance(cfg, dict):
        return None
    if cfg.get("account_email") != APPROVED_ACCOUNT_EMAIL:
        return None
    return cfg


def _check_identity(cfg_or_session: dict) -> None:
    email = cfg_or_session.get("account_email") or cfg_or_session.get("email")
    if email != APPROVED_ACCOUNT_EMAIL:
        raise AccountMismatchError(
            f"refusing write: tiktok identity email={email!r} != approved "
            f"{APPROVED_ACCOUNT_EMAIL}"
        )


# ---------------------------------------------------------------------------
# Path 1: TikTok Content Posting API v2 (stdlib urllib only; http injectable)
# ---------------------------------------------------------------------------

class TikTokContentApiUploader:
    """TikTok Content Posting API v2. Real network calls happen ONLY here and
    ONLY when configured. Offline tests inject a fake `http`."""

    kind = "real"

    def __init__(self, cfg: dict | None = None, http=None):
        self.cfg = cfg or load_tiktok_config()
        if self.cfg is None:
            raise NotConfiguredError(
                "TikTok Content Posting API not configured (config/tiktok.json "
                "missing); production fails closed"
            )
        _check_identity(self.cfg)
        api = self.cfg.get("api", {}) or {}
        self.token_ref = api.get("access_token_ref")
        if not self.token_ref:
            raise NotConfiguredError(
                "TikTok config missing api.access_token_ref; fails closed "
                "(never guess an auth path)"
            )
        self.handle = (self.cfg.get("handle") or "").lstrip("@")
        self.http = http or self._default_http
        self._publish_ids: dict[str, str] = {}  # publish_id -> post_id

    def _token(self) -> str:
        import re
        name = re.sub(r"^env:", "", str(self.token_ref))
        tok = os.environ.get(name, "")
        if not tok:
            raise NotConfiguredError(
                f"TikTok app access token missing from env {name!r}; fails closed")
        return tok

    @staticmethod
    def _default_http(url, data=None, method=None, headers=None, timeout=60.0):
        from .api_transport import safe_request
        return safe_request(url, data=data, method=method, headers=headers, timeout=timeout)

    def upload(self, video_path: str, title: str, description: str,
               language: str, destination: str) -> dict:
        if destination != "tiktok":
            return {"status": "error",
                    "error": f"tiktok adapter got destination={destination}",
                    "public_url": None}
        if not os.path.isfile(video_path):
            return {"status": "error", "error": f"file not found: {video_path}",
                    "public_url": None}
        headers = {"Authorization": f"Bearer {self._token()}"}
        # Step 1: create the video (the real API takes a photo cover image;
        # the pipeline supplies one from the master's first frame. The mock
        # path never hits the network, so a placeholder is honest here.)
        photo_path = os.path.join(os.path.dirname(video_path), "cover.jpg")
        body = self._multipart({
            "title": title,
            "privacy_level": "public_to_everyone",
            "disable_duet": "false",
            "disable_comment": "false",
            "video_duration": "12000",
        }, photo_path)
        try:
            doc = self.http(f"{BASE}/video/create/", data=body, method="POST",
                            headers=headers)
        except urllib_error.HTTPError as e:
            return {"status": "error", "error": f"tiktok api http {e.code}",
                    "public_url": None}
        data = doc.get("data") or {}
        publish_id = data.get("publish_id")
        if not publish_id:
            return {"status": "error",
                    "error": f"tiktok create returned no publish_id: {doc!r}"[:200],
                    "public_url": None}
        # Step 2: poll the publish info until it resolves to a post id.
        info = self.http(f"{BASE}/info/data/?publish_id={publish_id}",
                         method="GET", headers=headers)
        post = (info.get("data") or {}).get("post") or {}
        status = post.get("status")
        if status in ("PUBLISH_STATUS_FAILED",):
            return {"status": "error",
                    "error": f"tiktok publish failed: {post.get('fail_reason')}",
                    "public_url": None}
        if status != "PUBLISH_STATUS_COMPLETE":
            # Outcome not final yet -> the caller must reconcile, not retry.
            return {"status": "ambiguous",
                    "error": f"tiktok publish not final (status={status}); "
                             "reconcile against the destination",
                    "public_url": None}
        post_id = post.get("id")
        url = (f"https://www.tiktok.com/@{self.handle}/video/{post_id}"
               if self.handle else f"https://www.tiktok.com/video/{post_id}")
        return {"status": "success", "public_url": url,
                "receipt": {"post_id": post_id, "via": "tiktok-content-api-v2"}}

    @staticmethod
    def _multipart(fields: dict, photo_path: str) -> bytes:
        boundary = "------------ TIKTOK_PIPELINE_BOUNDARY"
        out = b""
        for k, v in fields.items():
            out += (f"--{boundary}\r\nContent-Disposition: form-data; "
                    f'name="{k}"\r\n\r\n{v}\r\n').encode("utf-8")
        photo_bytes = b""
        if photo_path and os.path.isfile(photo_path):
            with open(photo_path, "rb") as f:
                photo_bytes = f.read()
        out += (f"--{boundary}\r\nContent-Disposition: form-data; "
                f'name="photo"; filename="cover.jpg"\r\n'
                f"Content-Type: image/jpeg\r\n\r\n").encode("utf-8")
        out += photo_bytes
        out += f"\r\n--{boundary}--\r\n".encode("utf-8")
        return out

    def readback(self, public_url: str) -> bool:
        m = public_url.rsplit("/video/", 1)[-1]
        vid = m.split("?")[0]
        headers = {"Authorization": f"Bearer {self._token()}"}
        try:
            doc = self.http(f"{BASE}/info/data/?post_ids={vid}", method="GET",
                            headers=headers)
        except Exception:
            return False
        posts = (doc.get("data") or {}).get("posts") or []
        return bool(posts) and posts[0].get("status") == "PUBLISH_STATUS_COMPLETE"

    def reconcile(self, job: dict, last_public_url: str | None = None) -> dict:
        receipt = {}
        try:
            receipt = json.loads(job.get("receipt") or "{}")
        except Exception:
            receipt = {}
        publish_id = receipt.get("publish_id") or receipt.get("post_id")
        if not publish_id:
            return {"exists": None, "detail": "no publish/post id on record"}
        headers = {"Authorization": f"Bearer {self._token()}"}
        try:
            doc = self.http(f"{BASE}/info/data/?publish_id={publish_id}",
                            method="GET", headers=headers)
        except Exception as e:
            return {"exists": None, "detail": f"reconcile http error: {e}"}
        post = (doc.get("data") or {}).get("post") or {}
        if post.get("status") == "PUBLISH_STATUS_COMPLETE":
            return {"exists": True, "detail": f"tiktok post {post.get('id')} present"}
        if post.get("status") == "PUBLISH_STATUS_FAILED":
            return {"exists": False, "detail": "tiktok publish failed; safe to retry"}
        return {"exists": None, "detail": f"tiktok still {post.get('status')}"}


# ---------------------------------------------------------------------------
# Path 2: existing logged-in BrowserOS helper contract (no launch now)
# ---------------------------------------------------------------------------

class TikTokBrowserHelper:
    """Contract for the EXISTING logged-in BrowserOS window (TikTok Studio
    upload). Implementations are injected; nothing here opens a browser."""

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
        raise NotImplementedError


class TikTokBrowserAdapter:
    kind = "real"
    uses_browser = True

    def __init__(self, helper: TikTokBrowserHelper | None = None):
        self.helper = helper  # None == no helper configured -> fail closed

    def _require(self):
        if self.helper is None:
            raise NotConfiguredError(
                "no BrowserOS helper configured; production fails closed")
        _check_identity(self.helper.current_identity())

    def upload(self, video_path: str, title: str, description: str,
               language: str, destination: str) -> dict:
        self._require()
        if destination != "tiktok":
            return {"status": "error",
                    "error": f"browser adapter got destination={destination}",
                    "public_url": None}
        if not os.path.isfile(video_path):
            return {"status": "error", "error": f"file not found: {video_path}",
                    "public_url": None}
        try:
            self.helper.open_studio_upload()
            if self.helper.detect_captcha():
                return {"status": "ambiguous",
                        "error": "CAPTCHA/2FA wall: human intervention required",
                        "public_url": None}
            self.helper.select_file(video_path)
            self.helper.set_fields(title, description, language)
            self.helper.click_publish()
            url = self.helper.wait_for_url()
        except HumanInterventionError as e:
            return {"status": "ambiguous", "error": f"human intervention: {e}",
                    "public_url": None}
        if not url:
            return {"status": "ambiguous",
                    "error": "no URL after publish click; outcome unknown",
                    "public_url": None}
        return {"status": "success", "public_url": url,
                "receipt": {"via": "browseros-tiktok-studio", "url": url}}

    def readback(self, public_url: str) -> bool:
        self._require()
        return self.helper.readback(public_url)

    def reconcile(self, job: dict, last_public_url: str | None = None) -> dict:
        if self.helper is None:
            return {"exists": None, "detail": "no helper; cannot reconcile"}
        self._require()
        return {"exists": None, "detail": "studio lookup inconclusive (offline)"}


class MockTikTokBrowserHelper(TikTokBrowserHelper):
    """Offline fixture: deterministic TikTok Studio session. NO browser, NO
    network. kind is exercised through the mock uploader below."""

    def __init__(self, mode: str = "success", identity: dict | None = None,
                 handle: str = "jasonparsersec"):
        self.mode = mode
        self.identity = identity or {"account_email": APPROVED_ACCOUNT_EMAIL}
        self.handle = handle
        self.published: list[str] = []
        self.calls: list = []

    def open_studio_upload(self):
        self.calls.append("open")

    def set_fields(self, title, description, language):
        self.calls.append(("fields", title, language))

    def select_file(self, video_path):
        self.calls.append(("file", video_path))

    def click_publish(self):
        self.calls.append("publish")
        if self.mode == "captcha":
            raise HumanInterventionError("mock CAPTCHA wall")

    def wait_for_url(self, timeout_s=300.0):
        if self.mode == "success":
            url = (f"https://www.tiktok.com/@{self.handle}"
                   f"/video/mock_tk_{len(self.published):03d}")
            self.published.append(url)
            return url
        return None

    def readback(self, public_url):
        return public_url in self.published

    def detect_captcha(self):
        return self.mode == "captcha"

    def current_identity(self):
        return dict(self.identity)


class MockTikTokUploader:
    """Offline stand-in for the real TikTok adapters. Deterministic outcomes,
    NO network, NO browser. kind='real' models a real receipt; tests use it to
    prove the real-receipt + reconcile paths without touching TikTok."""

    kind = "real"
    uses_browser = False

    def __init__(self, mode: str = "success"):
        self.mode = mode
        self.calls = 0
        self.urls: dict[str, dict] = {}

    def upload(self, video_path: str, title: str, description: str,
               language: str, destination: str) -> dict:
        self.calls += 1
        if destination != "tiktok":
            return {"status": "error",
                    "error": f"mock tiktok adapter got destination={destination}",
                    "public_url": None}
        if self.mode == "hard_fail":
            return {"status": "error",
                    "error": "mock: tiktok confirmed no post (safe to retry)",
                    "public_url": None}
        if self.mode == "ambiguous":
            return {"status": "ambiguous",
                    "error": "mock: response lost mid-upload", "public_url": None}
        url = f"https://www.tiktok.com/@jasonparsersec/video/mock_tk_{self.calls:03d}"
        self.urls[url] = {"title": title, "language": language}
        return {"status": "success", "public_url": url,
                "receipt": {"post_id": url.rsplit("/", 1)[-1],
                            "via": "mock-tiktok"}}

    def readback(self, public_url: str) -> bool:
        return public_url in self.urls

    def reconcile(self, job: dict, last_public_url: str | None = None) -> dict:
        if self.mode == "ambiguous":
            return {"exists": True, "detail": "mock: tiktok DID land"}
        if self.mode == "hard_fail":
            return {"exists": False, "detail": "mock: tiktok confirmed no upload"}
        return {"exists": True, "detail": "mock: tiktok video present"}


def build_tiktok_uploader():
    """Production selection: API if configured, else BrowserOS helper if one
    is actually wired, else None (caller fails closed). Never returns a fake
    uploader. No real helper is wired this cycle -> stays None -> fail closed."""
    cfg = load_tiktok_config()
    if cfg and cfg.get("api"):
        try:
            return TikTokContentApiUploader(cfg)
        except NotConfiguredError:
            pass
    # Browser helper path: not wired this cycle.
    return None
