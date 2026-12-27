"""Publish a Studio DRAFT video by driving its Visibility step.

The uploader sometimes ends with the video saved as a draft ("Saved as
private") and the Publish button disabled, so the clip never goes public and
daily_batch records "no youtube url". This script opens the video's detail
page, clicks "Edit draft", opens the Visibility step, selects PUBLIC and saves.

Usage: python -m src.publish_draft --id <videoId> [--tab <targetId>] [--expect-title <title>]
Exit 0 and print "PUBLIC <url>" only after anonymous playback confirms that
this exact video is playable, public, and not unlisted. When provided, the
expected title must match both the Studio editor and the public player.
"""
import argparse
import json
import re
import time
import urllib.parse
import urllib.request

import websocket

CDP = "http://127.0.0.1:9104"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def public_ok(vid: str, expected_title: str | None = None) -> bool:
    try:
        req = urllib.request.Request(f"https://www.youtube.com/watch?v={vid}", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=12) as response:
            body = response.read().decode("utf-8", "replace")
        match = re.search(r"ytInitialPlayerResponse\s*=\s*", body)
        if not match:
            return False
        player, _ = json.JSONDecoder().raw_decode(body[match.end():])
        details = player.get("videoDetails", {})
        meta = player.get("microformat", {}).get("playerMicroformatRenderer", {})
        return (details.get("videoId") == vid and details.get("isPrivate") is False
                and (expected_title is None or details.get("title") == expected_title)
                and meta.get("isUnlisted") is False
                and player.get("playabilityStatus", {}).get("status") == "OK")
    except (OSError, ValueError, AttributeError):
        return False


def pick_studio_tab(targets, tid=None):
    pages = [p for p in targets if p.get("type") == "page"
             and urllib.parse.urlsplit(p.get("url") or "").hostname == "studio.youtube.com"
             and (tid is None or p.get("id") == tid)]
    if len(pages) != 1:
        raise RuntimeError("No unique existing YouTube Studio tab; nothing opened or changed")
    return pages[0]


class Tab:
    """Reuse the existing Studio tab without ever closing the browser tab."""

    def __init__(self, tid=None):
        with urllib.request.urlopen(CDP + "/json", timeout=10) as f:
            self.target = pick_studio_tab(json.load(f), tid)
        self.ws = websocket.create_connection(self.target["webSocketDebuggerUrl"],
                                             timeout=10, suppress_origin=True)
        self.seq = 0

    def call(self, method, params=None):
        self.seq += 1
        self.ws.send(json.dumps({"id": self.seq, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == self.seq:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result", {})

    def js(self, expr, timeout=30):
        self.ws.settimeout(timeout)
        r = self.call("Runtime.evaluate",
                      {"expression": expr, "returnByValue": True, "awaitPromise": True})
        return r.get("result", {}).get("value")

    def click(self, expr):
        rect = self.js(
            "(() => { const e=%s; if(!e || e.disabled || e.hasAttribute('disabled') || e.getAttribute('aria-disabled')==='true') return null; e.scrollIntoView({block:'center'});"
            " const q=e.getBoundingClientRect(); if(!q.width || !q.height) return null;"
            " return JSON.stringify({x:Math.round(q.x+q.width/2), y:Math.round(q.y+q.height/2)}); })()"
            % expr)
        if not rect:
            return False
        pos = json.loads(rect)
        for kind in ("mousePressed", "mouseReleased"):
            self.call("Input.dispatchMouseEvent",
                      {"type": kind, "x": pos["x"], "y": pos["y"],
                       "button": "left", "clickCount": 1})
        return True

    def close(self):
        self.ws.close()


PUBLIC_RADIO = "document.querySelector('tp-yt-paper-radio-button[name=PUBLIC]')"
EDITOR_SAVE = """[...document.querySelectorAll('ytcp-button#save,button#save,ytcp-button,button')]
    .find(e=>/^save$/i.test((e.innerText||'').trim()) && e.getClientRects().length)"""


def commit_public(tab, wizard):
    """Commit a confirmed Public selection in the exact video's current UI."""
    if not tab.js(f"(() => {{const r={PUBLIC_RADIO}; return !!(r && (r.checked || r.getAttribute('aria-checked')==='true'));}})()", timeout=8):
        raise RuntimeError("Could not confirm Public; no upload attempted")
    if wizard:
        saved = tab.click("document.querySelector('ytcp-uploads-dialog #done-button')")
    else:
        # Saved private videos use the Details editor rather than Edit draft.
        # Close its visibility popover if present, then persist the editor change.
        tab.click("document.querySelector('ytcp-video-visibility-select #done-button, #visibility-dialog #done-button')")
        saved = tab.click(EDITOR_SAVE)
    if not saved:
        raise RuntimeError("No enabled Studio action for this editor; no upload attempted")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", required=True)
    ap.add_argument("--tab")
    ap.add_argument("--expect-title", help="Exact title from the queued upload receipt")
    args = ap.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", args.id):
        ap.error("--id must be the exact 11-character video ID")
    if args.expect_title is not None and not args.expect_title.strip():
        ap.error("--expect-title must not be empty")
    url = f"https://studio.youtube.com/video/{args.id}/edit"
    public_url = f"https://www.youtube.com/shorts/{args.id}"
    if public_ok(args.id, args.expect_title):
        print("PUBLIC " + public_url, flush=True)
        return 0

    tab = None
    try:
        tab = Tab(args.tab)
        state = tab.js("({path:location.pathname, open:!!document.querySelector('ytcp-uploads-dialog')})", timeout=8)
        if state is None:
            raise RuntimeError("Studio renderer did not return page state; left it untouched")
        if state['open']:
            raise RuntimeError("Studio already has an open upload dialog; left it untouched")
        tab.call("Emulation.setFocusEmulationEnabled", {"enabled": True})
        tab.call("Page.setWebLifecycleState", {"state": "active"})
        if state['path'] != f'/video/{args.id}/edit':
            tab.call("Page.navigate", {"url": url})
            time.sleep(8)
        path = tab.js("location.origin+location.pathname", timeout=8)
        if path != url:
            raise RuntimeError("Studio did not open the exact video")
        if args.expect_title is not None:
            title = tab.js("(() => {const field = document.querySelector('#title-textarea #textbox, #title-textarea [contenteditable=true]'); return (field?.innerText || field?.textContent || '').trim();})()", timeout=8)
            if title != args.expect_title:
                raise RuntimeError("Studio title does not match the queued upload; visibility unchanged")
        tab.call("Emulation.setDeviceMetricsOverride", {"width": 1298, "height": 775, "deviceScaleFactor": 1, "mobile": False})
        body = tab.js("(document.body.innerText||'').replace(/\\s+/g,' ').slice(0,120)") or ""
        print("page:", body[:90], flush=True)
        if tab.js(f"(() => {{const b={EDITOR_SAVE}; return !!(b && !b.disabled && !b.hasAttribute('disabled') && b.getAttribute('aria-disabled')!=='true');}})()", timeout=8):
            raise RuntimeError("Studio already has an enabled Save button; existing changes left untouched")

        wizard = tab.click("[...document.querySelectorAll('button,ytcp-button')]"
                           ".find(e=>/^edit draft$/i.test((e.innerText||'').trim()))")
        if wizard:
            print("opened draft", flush=True)
            time.sleep(8)
        tab.click("[...document.querySelectorAll('*')]"
                  ".find(e=>/^Visibility$/.test((e.innerText||'').trim()) && !e.children.length)")
        for _ in range(10):
            if tab.js(f"!!({PUBLIC_RADIO})", timeout=8):
                break
            time.sleep(2)
        ok = tab.click(PUBLIC_RADIO)
        if not ok:
            raise RuntimeError("No enabled Public radio; no upload attempted")
        if tab.js("location.origin+location.pathname", timeout=8) != url:
            raise RuntimeError("Studio left the exact editor before save; no upload attempted")
        commit_public(tab, wizard)
        time.sleep(6)
        for _ in range(6):
            if public_ok(args.id, args.expect_title):
                print("PUBLIC " + public_url, flush=True)
                return 0
            time.sleep(5)
        print("Exact video not yet verified public; do not reattach the file", flush=True)
        return 1
    except (websocket.WebSocketException, OSError, RuntimeError) as exc:
        print(f"Draft recovery blocked: {type(exc).__name__}: {exc}", flush=True)
        return 1
    finally:
        if tab:
            tab.close()


if __name__ == "__main__":
    raise SystemExit(main())
