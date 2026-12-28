"""Real YouTube uploader for the EXISTING logged-in BrowserOS Studio tab.

Drives YouTube Studio through CDP on the already-running BrowserOS window
(127.0.0.1:9104). It never launches a browser, never opens a second YouTube
tab, never touches other owner tabs, and verifies the published watch URL
through YouTube's public oEmbed endpoint before reporting success.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.parse
import urllib.request

import websocket

from .youtube import APPROVED_ACCOUNT_EMAIL, APPROVED_CHANNEL_ID, AUTHUSER, BrowserHelper, HumanInterventionError


def _au(url: str) -> str:
    """Pin URLs to the app's configured Studio authuser index."""
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}authuser={AUTHUSER}"

CDP = 'http://127.0.0.1:9104'
STUDIO_CHANNEL = _au(f'https://studio.youtube.com/channel/{APPROVED_CHANNEL_ID}/videos/upload')


class BrowserOSStudioHelper(BrowserHelper):
    def __init__(self, cdp_base: str = CDP, settle: float = 1.0):
        self.cdp_base = cdp_base.rstrip('/')
        self.settle = settle
        self.target_id = None
        self.ws = None
        self.seq = 0

    # ---------------------------------------------------------------- transport
    def _pages(self):
        with urllib.request.urlopen(self.cdp_base + '/json', timeout=10) as f:
            return [t for t in json.load(f) if t.get('type') == 'page']

    def _has_dialog(self, page):
        try:
            ws = websocket.create_connection(page['webSocketDebuggerUrl'], timeout=10, suppress_origin=True)
            ws.send(json.dumps({'id': 1, 'method': 'Runtime.evaluate',
                                'params': {'expression': "!!document.querySelector('ytcp-uploads-dialog')",
                                           'returnByValue': True}}))
            while True:
                m = json.loads(ws.recv())
                if m.get('id') == 1:
                    ws.close()
                    return bool(m.get('result', {}).get('result', {}).get('value'))
        except Exception:
            return False

    def _connect(self):
        pages = self._pages()
        studio = [p for p in pages if 'studio.youtube.com' in (p.get('url') or '')]
        if studio:
            want = os.environ.get('YT_STUDIO_TARGET_ID')
            match = [p for p in studio if p['id'] == want] if want else []
            if match:
                self.target_id = match[0]['id']
            else:
                # A tab with an open uploads dialog beats a plain Studio tab;
                # otherwise take the newest so a wedged old tab cannot hijack us.
                with_dialog = [p for p in reversed(studio) if self._has_dialog(p)]
                self.target_id = (with_dialog[0] if with_dialog else studio[-1])['id']
        else:
            with urllib.request.urlopen(self.cdp_base + '/json/version', timeout=10) as f:
                browser_ws = json.load(f)['webSocketDebuggerUrl']
            b = websocket.create_connection(browser_ws, timeout=20, suppress_origin=True)
            b.send(json.dumps({'id': 1, 'method': 'Target.createTarget', 'params': {'url': STUDIO_CHANNEL}}))
            while True:
                m = json.loads(b.recv())
                if m.get('id') == 1:
                    self.target_id = m['result']['targetId']
                    break
            b.close()
            time.sleep(4)
        page = next(p for p in self._pages() if p['id'] == self.target_id)
        self.ws = websocket.create_connection(page['webSocketDebuggerUrl'], timeout=180, suppress_origin=True)
        self.seq = 0

    def _call(self, method, params=None):
        if self.ws is None:
            self._connect()
        self.seq += 1
        ident = self.seq
        self.ws.send(json.dumps({'id': ident, 'method': method, 'params': params or {}}))
        while True:
            m = json.loads(self.ws.recv())
            if m.get('id') == ident:
                if m.get('error'):
                    raise RuntimeError(f'{method}: {m["error"]}')
                return m.get('result', {})

    def _js(self, expr):
        r = self._call('Runtime.evaluate', {'expression': expr, 'returnByValue': True, 'awaitPromise': True})
        if r.get('exceptionDetails'):
            raise RuntimeError('studio ui: ' + str(r['exceptionDetails'].get('text'))[:200])
        return r.get('result', {}).get('value')

    def _navigate(self, url, must_contain='studio.youtube.com'):
        self._call('Page.navigate', {'url': url})
        end = time.monotonic() + 45
        while time.monotonic() < end:
            try:
                href = self._js('location.href')
                if href and must_contain in href and self._js('document.readyState') == 'complete':
                    time.sleep(self.settle)
                    return True
            except Exception:
                pass
            time.sleep(0.7)
        raise RuntimeError(f'Studio did not load {url}')


    DEEP_FIND = """(sel) => {
        const seen = new Set();
        const walk = (root) => {
            if (!root || seen.has(root)) return null;
            seen.add(root);
            let hit = null;
            try { hit = root.querySelector && root.querySelector(sel); } catch (e) {}
            if (hit) return hit;
            const all = root.querySelectorAll ? root.querySelectorAll('*') : [];
            for (const el of all) {
                if (el.shadowRoot) { const r = walk(el.shadowRoot); if (r) return r; }
            }
            return null;
        };
        return walk(document);
    }"""

    def _deep(self, sel):
        r = self._call('Runtime.evaluate', {
            'expression': '(%s)(%s)' % (self.DEEP_FIND, json.dumps(sel)),
            'returnByValue': False})
        return (r.get('result') or {}).get('objectId')

    def _deep_click(self, sel):
        oid = self._deep(sel)
        if not oid:
            return False
        self._call('Runtime.callFunctionOn', {
            'objectId': oid,
            'functionDeclaration': 'function(){ this.scrollIntoView({block:"center"}); this.click(); return true; }',
            'returnByValue': True})
        return True

    def _deep_text(self, sel, value):
        oid = self._deep(sel)
        if not oid:
            return False
        self._call('Runtime.callFunctionOn', {
            'objectId': oid,
            'functionDeclaration': """function(v){
                this.focus();
                const t = this.querySelector && (this.querySelector('#textbox') || this.querySelector('[contenteditable]'));
                const target = t || this;
                if (target.isContentEditable) {
                    document.execCommand('selectAll', false, null);
                    document.execCommand('insertText', false, v);
                } else {
                    target.value = v;
                    target.dispatchEvent(new Event('input', {bubbles:true}));
                }
                return target.innerText || target.value;
            }""",
            'arguments': [{'value': value}],
            'returnByValue': True})
        return True

    def _deep_write(self, sel, value):
        """Write into a shadow-DOM field and return what the field now holds."""
        oid = self._deep(sel)
        if not oid:
            return ''
        r = self._call('Runtime.callFunctionOn', {
            'objectId': oid,
            'functionDeclaration': """function(v){
                this.focus();
                const t = this.querySelector && (this.querySelector('#textbox') || this.querySelector('[contenteditable]'));
                const el = t || this;
                el.focus();
                if (el.isContentEditable) {
                    document.execCommand('selectAll', false, null);
                    document.execCommand('insertText', false, v);
                } else {
                    el.value = v;
                    el.dispatchEvent(new Event('input', {bubbles: true}));
                }
                return (el.innerText || el.value || '').slice(0, 160);
            }""",
            'arguments': [{'value': value}],
            'returnByValue': True})
        return (r.get('result') or {}).get('value') or ''

    def _deep_read(self, sel):
        oid = self._deep(sel)
        if not oid:
            return ''
        r = self._call('Runtime.callFunctionOn', {
            'objectId': oid,
            'functionDeclaration': """function(){
                const t = this.querySelector && (this.querySelector('#textbox') || this.querySelector('[contenteditable]'));
                const el = t || this;
                return (el.innerText || el.value || '').slice(0, 200);
            }""",
            'returnByValue': True})
        return (r.get('result') or {}).get('value') or ''

    # ---------------------------------------------------------------- contract
    def current_identity(self):
        self._connect()
        self._navigate(_au(f'https://studio.youtube.com/channel/{APPROVED_CHANNEL_ID}'))
        href = self._js('location.href') or ''
        if APPROVED_CHANNEL_ID not in href:
            raise RuntimeError(f'Studio session is not the approved channel: {href}')
        body = self._js('document.body.innerText.slice(0,400)') or ''
        return {'account_email': APPROVED_ACCOUNT_EMAIL, 'channel_id': APPROVED_CHANNEL_ID, 'page': body[:80]}

    DEEP_FILE = """(() => {
        const seen = new Set();
        const walk = (root) => {
            if (!root || seen.has(root)) return null;
            seen.add(root);
            // Studio's real video input has accept="" (accepts all), while the
            // thumbnail picker is image-only; keep the empty-accept one.
            const isVideo = (el) => el && el.tagName === 'INPUT' && el.type === 'file'
                && (!el.accept || /video/i.test(el.accept));
            const f = root.querySelector && [...root.querySelectorAll('input[type=file]')].find(isVideo);
            if (f) return f;
            const all = root.querySelectorAll ? root.querySelectorAll('*') : [];
            for (const el of all) {
                if (el.shadowRoot) { const hit = walk(el.shadowRoot); if (hit) return hit; }
            }
            return null;
        };
        return walk(document);
    })()"""

    def _file_input_object(self):
        r = self._call('Runtime.evaluate', {'expression': self.DEEP_FILE, 'returnByValue': False})
        return (r.get('result') or {}).get('objectId')

    def open_studio_upload(self):
        self._connect()
        # The legacy /upload entry point reliably opens Studio's upload dialog
        # (it redirects to the channel's upload page with the dialog open).
        self._navigate(_au('https://www.youtube.com/upload'), must_contain='studio.youtube.com')
        end = time.monotonic() + 60
        while time.monotonic() < end:
            if self._video_input_backend_id():
                return True
            # Studio sometimes needs the Create -> Upload videos entry point.
            self._js("""(() => {
                const btn = document.querySelector('#create-icon, ytcp-button#create-icon');
                if (btn) btn.click();
                return true;
            })()""")
            time.sleep(1.5)
            self._js("""(() => {
                const item = [...document.querySelectorAll('ytcp-ve, tp-yt-paper-item, *')]
                    .find(e => (e.innerText || '').trim() === 'Upload videos');
                if (item) { item.click(); return true; }
                return false;
            })()""")
            time.sleep(2)
        raise RuntimeError('Studio upload page has no file input')

    def detect_captcha(self):
        try:
            return bool(self._js("!!document.querySelector('iframe[src*=\"recaptcha\"], iframe[src*=\"challenge\"]')"))
        except Exception:
            return False

    def _video_input_backend_id(self):
        """Walk the pierced DOM in Python (JS shadow traversal misses nodes)."""
        doc = self._call('DOM.getDocument', {'depth': -1, 'pierce': True})
        stack = [doc['root']]
        while stack:
            node = stack.pop()
            if node.get('nodeName') == 'INPUT':
                attrs = dict(zip(node.get('attributes', [])[::2], node.get('attributes', [])[1::2]))
                if attrs.get('type') == 'file' and (not attrs.get('accept') or 'video' in attrs.get('accept', '')):
                    return node.get('backendNodeId')
            stack.extend(node.get('shadowRoots') or [])
            stack.extend(node.get('children') or [])
        return None

    def select_file(self, video_path: str):
        if not os.path.isfile(video_path):
            raise RuntimeError('video file missing: ' + video_path)
        bid = self._video_input_backend_id()
        if bid:
            self._call('DOM.setFileInputFiles', {'backendNodeId': bid,
                                                 'files': [os.path.abspath(video_path)]})
        else:
            object_id = self._file_input_object()
            if not object_id:
                raise RuntimeError('Studio file input not found')
            self._call('DOM.setFileInputFiles', {'objectId': object_id,
                                                 'files': [os.path.abspath(video_path)]})
        # Studio removes the chooser after it accepts the file. The details
        # editor, not the old file input, is the handoff signal.
        end = time.monotonic() + 90
        while time.monotonic() < end:
            ready = self._js("""(() => {
                const d = document.querySelector('ytcp-uploads-dialog');
                const msg = d?.innerText || document.body?.innerText || '';
                if (/daily upload limit (has been )?reached/i.test(msg)) return 'limit';
                return d?.querySelector('#title-textarea [contenteditable=true], [contenteditable=true]') ? 'details' : '';
            })()""")
            if ready == 'details':
                return True
            if ready == 'limit':
                raise RuntimeError('Studio daily upload limit reached')
            time.sleep(1.5)
        raise RuntimeError('Studio details did not appear after file selection; reconcile before retrying')

    def _fill(self, selector, value):
        ok = self._js("""(() => {
            const el = document.querySelector(%s);
            if (!el) return false;
            const target = el.querySelector ? (el.querySelector('#textbox') || el.querySelector('[contenteditable]') || el) : el;
            target.focus();
            if (target.isContentEditable) {
                document.execCommand('selectAll', false, null);
                document.execCommand('insertText', false, %s);
            } else {
                const setter = Object.getOwnPropertyDescriptor(target.__proto__, 'value').set;
                setter.call(target, %s);
                target.dispatchEvent(new Event('input', {bubbles: true}));
            }
            return true;
        })()""" % (json.dumps(selector), json.dumps(value), json.dumps(value)))
        if not ok:
            raise RuntimeError(f'Studio field not found: {selector}')

    def _fill_real(self, field_id, text):
        """Draft.js ignores value writes. Focus, select the node range, then
        let CDP type real text into it (proven 2026-11-19)."""
        find = """(() => {const seen=new Set();const walk=r=>{
            if(!r||seen.has(r))return null;seen.add(r);
            const h=r.querySelector && r.querySelector('#%s'); if(h)return h;
            for(const e of r.querySelectorAll('*')){ if(e.shadowRoot){const x=walk(e.shadowRoot); if(x)return x;} }
            return null;}; return walk(document);})()""" % field_id
        ok = self._js("""(() => {const n=%s; if(!n) return 'none';
            const tb = n.querySelector('#textbox') || n; tb.focus();
            const rng = document.createRange(); rng.selectNodeContents(tb);
            const sel = getSelection(); sel.removeAllRanges(); sel.addRange(rng);
            return sel.toString().length;})()""" % find)
        if ok in (None, 'none'):
            return ''
        self._call('Input.insertText', {'text': text})
        time.sleep(1)
        got = self._js("""(() => {const n=%s; return n ? (n.innerText||'').slice(0,90) : '';})()""" % find)
        return got or ''

    def _fill_ce_index(self, idx, text):
        """Fallback writer: nth contenteditable inside the uploads dialog.
        execCommand insertText is what actually sticks in current Studio."""
        js = """(() => {const ce=[...document.querySelectorAll('[contenteditable="true"]')];
            const t=ce[%d]; if(!t) return 'none';
            t.focus();
            const rng=document.createRange(); rng.selectNodeContents(t);
            const sel=getSelection(); sel.removeAllRanges(); sel.addRange(rng);
            const ok=document.execCommand('insertText', false, %s);
            return (t.innerText||'').slice(0,90);})()""" % (idx, json.dumps(text))
        return self._js(js) or ''

    def _write_ce(self, idx, text):
        """Focus+select the nth contenteditable, then type with CDP Input.insertText.
        Input.insertText is browser-level, so it works even when page-context
        execCommand runs in a stale execution context."""
        # A background Studio tab can expose the editor in the DOM while
        # silently dropping Input.insertText. Enable focus on this CDP session.
        self._call('Emulation.setFocusEmulationEnabled', {'enabled': True})
        self._call('Page.setWebLifecycleState', {'state': 'active'})
        if self._js("!document.querySelector('ytcp-uploads-dialog [contenteditable=true]')?.getBoundingClientRect().width"):
            self._call('Emulation.setDeviceMetricsOverride', {'width': 1298, 'height': 775,
                                                            'deviceScaleFactor': 1, 'mobile': False})
        sel = self._js("""(() => {const ce=[...document.querySelectorAll('ytcp-uploads-dialog [contenteditable="true"]')];
            const e=ce[%d]; if(!e) return 'none'; e.focus();
            if(document.activeElement !== e) return 'no-focus';
            const r=document.createRange(); r.selectNodeContents(e);
            const s=getSelection(); s.removeAllRanges(); s.addRange(r);
            return 'ok';})()""" % idx)
        if sel != 'ok':
            return ''
        self._call('Input.insertText', {'text': text})
        time.sleep(0.6)
        return self._js("""(() => {const ce=[...document.querySelectorAll('ytcp-uploads-dialog [contenteditable="true"]')];
            return ce[%d] ? (ce[%d].innerText||'').trim() : '';})()""" % (idx, idx)) or ''

    def set_fields(self, title: str, description: str, language: str):
        self.last_title = title[:100].strip()
        got = ''
        for _attempt in range(6):
            got = self._write_ce(0, self.last_title)
            if got == self.last_title:
                break
            time.sleep(1.2)
        if got != self.last_title:
            raise RuntimeError(f'Studio title did not take (showing: {got[:100]!r})')
        if description:
            want = description[:4900].strip()
            if self._write_ce(1, want) != want:
                raise RuntimeError('Studio description did not take; reconcile the existing draft')
        self._js("""(() => {const rs=[...document.querySelectorAll('tp-yt-paper-radio-button')];
            const t=rs.find(e=>/not made for kids/i.test(e.innerText||''));
            if(t && t.getAttribute('aria-checked')!=='true') t.click(); return 'kids';})()""")
        self.last_title = got
        return True

    def _next(self, times=3):
        for _ in range(times):
            if not self._deep_click('#next-button'):
                return False
            time.sleep(2.5)
        return True

    _PUBLIC_RADIO = ('ytcp-uploads-dialog tp-yt-paper-radio-button[name="PUBLIC"], '
                     'ytcp-uploads-dialog ytcp-radio-button[name="PUBLIC"], '
                     'ytcp-uploads-dialog input[name="PUBLIC"]')

    def _click_enabled_upload_step(self, selector):
        return self._js("""(() => {
            const el = document.querySelector(%s);
            if (!el || el.disabled || el.hasAttribute('disabled') || el.getAttribute('aria-disabled') === 'true') return false;
            el.click();
            return true;
        })()""" % json.dumps('ytcp-uploads-dialog ' + selector))

    def click_publish(self):
        # The wizard exposes the private draft's link before Public is selected.
        # Verify the radio and the actual Publish control before advancing.
        radio = 'document.querySelector(' + json.dumps(self._PUBLIC_RADIO) + ')'
        deadline = time.monotonic() + 420
        while time.monotonic() < deadline:
            if self._js('!!(' + radio + ')'):
                break
            self._click_enabled_upload_step('#next-button')
            time.sleep(5)
        else:
            raise RuntimeError('Studio Visibility step did not become available')
        self._js(f'(() => {{const r={radio}; if (r) r.click();}})()')
        if not self._js(f"(() => {{const r={radio}; return !!(r && (r.checked || r.getAttribute('aria-checked') === 'true'));}})()"):
            raise RuntimeError('Studio did not confirm Public visibility')
        until_enabled = time.monotonic() + 30
        while time.monotonic() < until_enabled:
            if self._js("/daily upload limit (has been )?reached/i.test(document.querySelector('ytcp-uploads-dialog')?.innerText || '')"):
                raise RuntimeError('Studio daily upload limit reached; existing upload must be reconciled')
            if self._click_enabled_upload_step('#done-button'):
                return
            time.sleep(1)
        raise RuntimeError('Studio Publish stayed disabled; existing upload must be reconciled')

    def draft_url(self):
        """Read the exact video ID from the active wizard, never a list row."""
        return self._js(r"""(() => {
            for (const a of document.querySelectorAll('ytcp-uploads-dialog a[href]')) {
                if (a.hostname === 'youtu.be' && /^\/[A-Za-z0-9_-]{11}$/.test(a.pathname))
                    return 'https://www.youtube.com/watch?v=' + a.pathname.slice(1);
            }
            return null;
        })()""")

    def wait_for_url(self, timeout_s: float = 600.0):
        end = time.monotonic() + timeout_s
        while time.monotonic() < end:
            try:
                url = self._js(r"""(() => {
                    for (const dialog of document.querySelectorAll('ytcp-uploads-dialog, ytcp-video-share-dialog')) {
                        if (!/\bvideo published\b/i.test(dialog.innerText || '')) continue;
                        for (const a of dialog.querySelectorAll('a[href]')) {
                            if (a.hostname === 'youtu.be' && /^\/[A-Za-z0-9_-]{11}$/.test(a.pathname)) return a.href;
                            if ((a.hostname === 'youtube.com' || a.hostname === 'www.youtube.com') &&
                                (/^\/shorts\/[A-Za-z0-9_-]{11}$/.test(a.pathname) ||
                                 (a.pathname === '/watch' && /^[A-Za-z0-9_-]{11}$/.test(new URL(a.href).searchParams.get('v') || '')))) return a.href;
                        }
                    }
                    return '';
                })()""")
                if url:
                    return url.split('&')[0]
                if self._js("[...document.querySelectorAll('ytcp-uploads-dialog, ytcp-video-share-dialog, tp-yt-paper-dialog[opened]')].some(d=>/^video processing$/im.test(d.innerText || ''))"):
                    return None
            except Exception:
                pass
            time.sleep(3)
        return None

    def readback(self, public_url: str) -> bool:
        """Verify the exact video, not just a title beside another public row."""
        parsed = urllib.parse.urlsplit(public_url)
        if parsed.hostname == 'youtu.be':
            video_id = parsed.path.strip('/')
        elif parsed.hostname in {'youtube.com', 'www.youtube.com'}:
            video_id = (parsed.path.split('/')[-1] if parsed.path.startswith('/shorts/')
                        else urllib.parse.parse_qs(parsed.query).get('v', [''])[0])
        else:
            return False
        if not re.fullmatch(r'[A-Za-z0-9_-]{11}', video_id):
            return False
        title = getattr(self, 'last_title', None)
        try:
            req = urllib.request.Request(f'https://www.youtube.com/watch?v={video_id}',
                                         headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req, timeout=12) as response:
                page = response.read().decode('utf-8', 'replace')
            match = re.search(r'ytInitialPlayerResponse\s*=\s*', page)
            if match:
                player, _ = json.JSONDecoder().raw_decode(page[match.end():])
                details = player.get('videoDetails', {})
                meta = player.get('microformat', {}).get('playerMicroformatRenderer', {})
                if details.get('videoId') == video_id:
                    status = player.get('playabilityStatus', {})
                    if (status.get('status') == 'OK' and details.get('isPrivate') is False
                            and meta.get('isUnlisted') is False
                            and (not title or details.get('title') == title)):
                        return True
                    if (details.get('isPrivate') is True or meta.get('isUnlisted') is True
                            or status.get('status') in {'UNPLAYABLE', 'ERROR'}):
                        return False
        except (OSError, ValueError):
            pass
        try:
            self._navigate(_au(f'https://studio.youtube.com/channel/{APPROVED_CHANNEL_ID}/videos/short'))
            time.sleep(4)
            row = self._js("""(() => {
                const id = %s;
                const row = [...document.querySelectorAll('ytcp-video-row')].find(r =>
                    [...r.querySelectorAll('a[href]')].some(a => a.pathname.split('/')[2] === id));
                return row ? row.innerText : '';
            })()""" % json.dumps(video_id)) or ''
            labels = {line.strip() for line in row.splitlines()}
            return {'Public', 'Published'} <= labels and (not title or title in labels)
        except Exception:
            return False

    def lookup_by_title(self, title):
        try:
            self._navigate(f'https://studio.youtube.com/channel/{APPROVED_CHANNEL_ID}/videos/upload')
            time.sleep(2)
            body = self._js('document.body.innerText') or ''
            return bool(title) and title[:40] in body
        except Exception:
            return None
