"""Real TikTok uploader for the EXISTING logged-in BrowserOS TikTok Studio tab.

Drives TikTok Studio over CDP on the already-running BrowserOS window
(127.0.0.1:9104). It never launches a browser, reuses the one owner tab,
never closes anything, and verifies the published video URL from the
account's own content list before reporting success.
"""
from __future__ import annotations

import json
import time
import urllib.request

import websocket

from .tiktok import (
    AccountMismatchError,
    HumanInterventionError,
    NotConfiguredError,
    TikTokBrowserHelper,
)

CDP = 'http://127.0.0.1:9104'
UPLOAD_URL = 'https://www.tiktok.com/tiktokstudio/upload?from=upload'
CONTENT_URL = 'https://www.tiktok.com/tiktokstudio/content'


class BrowserOSTikTokHelper(TikTokBrowserHelper):
    def __init__(self, cdp_base: str = CDP, handle: str = '', settle: float = 1.0):
        self.cdp_base = cdp_base.rstrip('/')
        self.handle = (handle or '').lstrip('@')
        self.settle = settle
        self.target_id = None
        self.ws = None
        self.seq = 0
        self.expected_caption = None
        self.prior_post_ids = None
        self.confirmed_url = None

    # ---------------------------------------------------------------- transport
    def _pages(self):
        with urllib.request.urlopen(self.cdp_base + '/json', timeout=10) as f:
            return [t for t in json.load(f) if t.get('type') == 'page']

    def _connect(self):
        tabs = [t for t in self._pages() if 'tiktok.com' in (t.get('url') or '')]
        studio = [t for t in tabs if 'tiktokstudio' in (t.get('url') or '')] or tabs
        if not studio:
            raise HumanInterventionError(
                'no logged-in TikTok tab in BrowserOS (open tiktok.com/tiktokstudio once)')
        self.target_id = studio[0]['id']
        self.ws = websocket.create_connection(
            studio[0]['webSocketDebuggerUrl'], timeout=60, suppress_origin=True)
        return studio[0]

    def _call(self, method, params=None, _retry=True):
        self.seq += 1
        try:
            self.ws.send(json.dumps({'id': self.seq, 'method': method, 'params': params or {}}))
            while True:
                msg = json.loads(self.ws.recv())
                if msg.get('id') == self.seq:
                    if 'error' in msg:
                        raise RuntimeError(f'{method}: {msg["error"]}')
                    return msg.get('result', {})
        except Exception:
            if not _retry:
                raise
            self._reconnect()
            return self._call(method, params, _retry=False)

    def _js(self, expr):
        r = self._call('Runtime.evaluate', {
            'expression': expr, 'returnByValue': True, 'awaitPromise': True})
        return r.get('result', {}).get('value')

    def _reconnect(self):
        """Fresh websocket to the CURRENT tiktok tab (navigation kills the old one)."""
        try:
            if self.ws:
                self.ws.close()
        except Exception:
            pass
        self.ws = None
        tabs = [t for t in self._pages() if 'tiktok.com' in (t.get('url') or '')]
        if not tabs:
            raise HumanInterventionError('TikTok tab disappeared')
        stu = [t for t in tabs if 'tiktokstudio' in (t.get('url') or '')] or tabs
        self.target_id = stu[0]['id']
        self.ws = websocket.create_connection(
            stu[0]['webSocketDebuggerUrl'], timeout=60, suppress_origin=True)

    def _navigate(self, url):
        try:
            self._call('Page.navigate', {'url': url})
        except Exception:
            pass  # the renderer context is replaced on navigation
        time.sleep(3.0)
        self._reconnect()
        time.sleep(2.0)

    def current_identity(self):
        self._connect()
        self._navigate(CONTENT_URL)
        time.sleep(4)
        handle = self._js("""(() => {
          const m = document.body.innerText.match(/@[\\w.]+/);
          return m ? m[0] : '';
        })()""")
        self.ws.close()
        if self.handle and handle and self.handle.lower() not in handle.lower():
            raise AccountMismatchError(f'expected @{self.handle}, tab shows {handle}')
        return {'handle': handle or ('@' + self.handle if self.handle else ''), 'page': CONTENT_URL}

    def ensure_responsive(self):
        """Fail closed on a wedged owner tab; never replace or close it."""
        if self._js('1+1') != 2:
            raise HumanInterventionError('existing TikTok Studio tab is not responsive')
        return True

    def _post_rows(self):
        return self._js(r"""(() => {
          if (location.origin !== 'https://www.tiktok.com' ||
              !location.pathname.startsWith('/tiktokstudio/content')) return null;
          return [...document.querySelectorAll('a[href*="/video/"]')].flatMap(a => {
            const m=a.pathname.match(/^\/@([^/]+)\/video\/(\d+)$/);
            const caption=(a.innerText || '').trim();
            if (!m || !caption) return [];
            let row=a;
            for (let j=0;j<13 && row;j++,row=row.parentElement) {
              const publicButton=[...row.querySelectorAll('button')]
                  .find(b=>['Everyone','creatorCenter_content_privacy_public'].includes(b.innerText.trim()));
              if (row.querySelectorAll('a[href*="/video/"]').length>1) break;
              if(publicButton) return [{id:m[2],handle:m[1],caption,url:a.href,public:true}];
            }
            return [{id:m[2],handle:m[1],caption,url:a.href,public:false}];
          });
        })()""")

    def _read_caption(self):
        return self._js("""(() => {const eds=[...document.querySelectorAll('[contenteditable=true]')];
            const ed=eds.find(e=>/caption|public-DraftEditor-content/i.test(e.className||'')||
                /caption/i.test(e.getAttribute('data-e2e')||''))||eds[0];
            return ed ? (ed.innerText||'') : null;})()""")

    @staticmethod
    def _clean_caption(text):
        return ' '.join((text or '').split())

    def _assert_caption(self, got):
        if not self.expected_caption or self._clean_caption(got) != self.expected_caption:
            raise HumanInterventionError('TikTok caption changed or did not take; stopped before posting')

    # ------------------------------------------------------------------- upload
    def open_studio_upload(self):
        self._connect()
        self.ensure_responsive()
        self.expected_caption = self.confirmed_url = None
        rows = self._post_rows()
        if not rows:
            raise HumanInterventionError('TikTok pre-upload content list was unavailable; no file selected')
        self.prior_post_ids = {row['id'] for row in rows}
        for attempt in range(3):
            try:
                self.ensure_responsive()
                self._navigate(UPLOAD_URL)
                end = time.monotonic() + 45
                while time.monotonic() < end:
                    n = self._js("document.querySelectorAll('input[type=file]').length")
                    if n:
                        return True
                    time.sleep(2)
            except Exception as e:
                print(f'  tiktok open attempt {attempt + 1} failed: {type(e).__name__}', flush=True)
            try:
                self._reconnect()
            except Exception:
                pass
        raise HumanInterventionError('TikTok upload page never showed a file input')

    def _file_input_object(self):
        # depth -1 on TikTok Studio's huge DOM takes minutes and reads as a
        # websocket timeout; the input is in the light DOM, so ask shallow.
        doc = self._call('DOM.getDocument', {'depth': 1})
        node = self._call('DOM.querySelector', {
            'nodeId': doc['root']['nodeId'], 'selector': 'input[type=file]'})
        if not node.get('nodeId'):
            raise HumanInterventionError('file input vanished from the upload page')
        obj = self._call('DOM.resolveNode', {'nodeId': node['nodeId']})
        return obj['object']['objectId']

    def select_file(self, video_path: str):
        obj = self._file_input_object()
        self._call('DOM.setFileInputFiles', {'files': [video_path], 'objectId': obj}, _retry=False)
        end = time.monotonic() + 180
        while time.monotonic() < end:
            state = self._js("""JSON.stringify({
              editors: document.querySelectorAll('[contenteditable=true]').length,
              uploading: /Uploading|Processing/i.test(document.body.innerText),
              txt: document.body.innerText.slice(0,160)})""")
            st = json.loads(state or '{}')
            if st.get('editors'):
                time.sleep(3)
                return True
            time.sleep(3)
        raise HumanInterventionError('TikTok never showed the caption editor after file select')

    def set_fields(self, title: str, description: str, language: str = 'en'):
        """Caption editor. Studio pre-fills the FILENAME, so select the editor's
        whole contents with a Range before typing (execCommand/clear do not
        register with Draft.js)."""
        caption = (description or title or '').strip()[:2100]
        self.expected_caption = self._clean_caption(caption)
        if not self.expected_caption:
            raise HumanInterventionError('TikTok needs a nonempty caption')
        target = """(() => {
            const eds=[...document.querySelectorAll('[contenteditable=true]')];
            const ed=eds.find(e=>/caption|public-DraftEditor-content/i.test(e.className||'')||
                /caption/i.test(e.getAttribute('data-e2e')||''))||eds[0];
            if(!ed) return null;
            ed.focus();
            const r=document.createRange(); r.selectNodeContents(ed);
            const s=getSelection(); s.removeAllRanges(); s.addRange(r);
            return {len:s.toString().length, tag:ed.getAttribute('data-e2e')||ed.className||''};
        })()"""
        info = self._js(target)
        if not info:
            raise HumanInterventionError('TikTok caption editor not found')
        self._call('Input.insertText', {'text': caption}, _retry=False)
        time.sleep(1)
        got = self._read_caption()
        self._assert_caption(got)
        return got

    def click_publish(self):
        end = time.monotonic() + 180
        last = ''
        while time.monotonic() < end:
            self._assert_caption(self._read_caption())
            state = self._js(r"""(() => {
              if (location.origin !== 'https://www.tiktok.com' || !location.pathname.startsWith('/tiktokstudio/upload')) return 'wrong-page';
              const b = [...document.querySelectorAll('button')].find(e=>e.innerText.trim()==='Post');
              const txt = document.body.innerText;
              if (/\bUploading\b|\d+(?:\.\d+)?\s*%/.test(txt) || !/\bUploaded\b/.test(txt)) return 'uploading';
              if (!b || b.disabled || b.getAttribute('aria-disabled') === 'true') return 'disabled';
              return 'ready';
            })()""")
            last = state
            if state == 'wrong-page':
                raise HumanInterventionError('TikTok tab moved away from the upload page')
            if state == 'ready':
                return self._confirm_post()
            time.sleep(3)
        raise HumanInterventionError('TikTok Post button never became clickable (last=%s)' % last)

    def _confirm_post(self):
        # Compare the entire caption and click in one renderer action, so a late
        # Draft.js render cannot reset to the filename between check and click.
        script = r"""(() => {
          if (location.origin !== 'https://www.tiktok.com' || !location.pathname.startsWith('/tiktokstudio/upload')) return false;
          const eds=[...document.querySelectorAll('[contenteditable=true]')];
          const ed=eds.find(e=>/caption|public-DraftEditor-content/i.test(e.className||'')||
            /caption/i.test(e.getAttribute('data-e2e')||''))||eds[0];
          if (!ed || ed.innerText.trim().replace(/\s+/g,' ') !== %s) return false;
          const b=[...document.querySelectorAll('button')].find(x=>x.innerText.trim()===%s && !x.disabled && x.getAttribute('aria-disabled')!=='true');
          if (!b) return false;
          b.click(); return true;
        })()"""
        def click(label):
            result = self._call('Runtime.evaluate', {'returnByValue': True, 'expression': script % (
                json.dumps(self.expected_caption), json.dumps(label))}, _retry=False)
            return result.get('result', {}).get('value') is True

        if not click('Post'):
            raise HumanInterventionError('TikTok caption or Post button changed before submission')
        for _ in range(10):
            time.sleep(3)
            if self._js("location.pathname.startsWith('/tiktokstudio/content')"):
                return True
            if click('Post now'):
                return True
        raise HumanInterventionError('TikTok confirm state unknown; check the existing upload before retrying')

    def _match_post(self, rows):
        matches = {row['id']: row['url'] for row in (rows or [])
                   if self.prior_post_ids is not None and row['id'] not in self.prior_post_ids
                   and (not self.handle or row['handle'].casefold() == self.handle.casefold())
                   and row['public'] and self._clean_caption(row['caption']) == self.expected_caption}
        return next(iter(matches.values())) if len(matches)==1 else None

    def wait_for_url(self, timeout_s: float = 300.0):
        end = time.monotonic() + timeout_s
        try:
            while time.monotonic() < end:
                rows = self._post_rows()
                if rows is not None:
                    url = self._match_post(rows)
                    if url:
                        self.confirmed_url = url
                        return url
                    self._navigate(CONTENT_URL)
                else:
                    # Do not move away from an upload/confirm view before Studio does.
                    time.sleep(4)
            return None
        finally:
            if self.ws:
                self.ws.close()

    def readback(self, public_url: str) -> bool:
        # wait_for_url read the exact ID, account, caption and Everyone state
        # from Studio. A generic video page or oEmbed is not proof.
        return bool(public_url and public_url == self.confirmed_url)
