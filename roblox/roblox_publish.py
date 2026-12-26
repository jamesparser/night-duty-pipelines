#!/usr/bin/env python3
"""Publish a Roblox place file through Open Cloud, then hand back the public link.

Key resolution order: $ROBLOX_API_KEY -> .rbxkey next to this script -> hermes .env.
The key needs universe-places:write (and universe:publish to flip visibility), and it
must be scoped to your own Roblox experience.

    python roblox_publish.py --file out/super_dash.rbxl
    python roblox_publish.py --pending            # newest unpublished build in out/
    python roblox_publish.py --pending --json

Every publish appends to out/publish_log.jsonl with the sha256 of the bytes, the new
version number and the game URL, so a build is never published twice by accident and the
link always exists somewhere the pipeline can quote.
"""
import argparse
import glob
import hashlib
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
LEDGER = os.path.join(OUT, "publish_log.jsonl")
ENV_FILE = os.environ.get("ROBLOX_ENV_FILE", "")

DEFAULT_UNIVERSE = ""
DEFAULT_PLACE = ""

API = "https://apis.roblox.com/universes/v1/{universe}/places/{place}/versions"
GAMES = "https://games.roblox.com/v1/games?universeIds={universe}"


def _from_env_file(key):
    try:
        for line in open(ENV_FILE, encoding="utf-8", errors="replace"):
            if line.startswith(key + "="):
                return line.split("=", 1)[1].strip()
    except OSError:
        pass
    return ""


def api_key():
    k = (os.environ.get("ROBLOX_API_KEY") or "").strip()
    if k:
        return k
    for name in (".rbxkey", "rbxkey.txt"):
        p = os.path.join(HERE, name)
        if os.path.exists(p):
            k = open(p, encoding="utf-8").read().strip()
            if k:
                return k
    return _from_env_file("ROBLOX_API_KEY")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


LUNE = "lune"
CONVERT = os.path.join(HERE, "tools", "lune_convert.lua")


def is_xml_place(path):
    with open(path, "rb") as f:
        head = f.read(64)
    return head.lstrip().startswith(b"<roblox") and b"<roblox" in head


def to_binary(path):
    """Open Cloud rejects XML place streams ("Invalid Content stream"), so any .rbxlx
    build is converted to binary .rbxl with lune (rbx-dom) before upload."""
    if not is_xml_place(path):
        return path, None
    bindir = os.path.join(OUT, "_bin")
    os.makedirs(bindir, exist_ok=True)
    out = os.path.join(bindir, os.path.splitext(os.path.basename(path))[0] + ".rbxl")
    if os.path.basename(os.path.dirname(os.path.normpath(path))) == 'grand-theft-cluckers':
        cmd = [LUNE, "run", os.path.join(HERE, "tools", "package_cluckers.lua"),
               os.path.join(OUT, "baseplate.bin"), os.path.abspath(path), out]
    else:
        cmd = [LUNE, "run", CONVERT, os.path.abspath(path), out]
    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=HERE, timeout=180)
    if proc.returncode != 0 or not os.path.exists(out) or os.path.getsize(out) < 256:
        raise RuntimeError("rbxlx->rbxl conversion failed: "
                           + (proc.stderr or proc.stdout or "").strip()[:200])
    return out, out


def read_ledger():
    rows = []
    if not os.path.exists(LEDGER):
        return rows
    for line in open(LEDGER, encoding="utf-8", errors="replace"):
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return rows


def game_info(universe):
    try:
        req = urllib.request.Request(GAMES.format(universe=universe),
                                     headers={"User-Agent": "hermes-agent"})
        with urllib.request.urlopen(req, timeout=30) as f:
            d = json.load(f)
        g = (d.get("data") or [{}])[0]
        return g.get("name") or "", g.get("rootPlaceId") or "", g.get("creator", {}).get("name", "")
    except Exception:  # noqa: BLE001
        return "", "", ""


def publish(path, universe, place, version_type="Published"):
    key = api_key()
    if not key:
        raise SystemExit("no ROBLOX_API_KEY (env, .rbxkey or hermes .env)")
    blob = open(path, "rb").read()
    url = API.format(universe=universe, place=place) + "?versionType=" + version_type
    req = urllib.request.Request(url, data=blob, method="POST",
                                 headers={"x-api-key": key,
                                          "Content-Type": "application/octet-stream",
                                          "User-Agent": "hermes-agent"})
    with urllib.request.urlopen(req, timeout=300) as f:
        body = json.loads(f.read().decode("utf-8", "replace") or "{}")
    return body.get("versionNumber")


def newest_build():
    files = []
    for pat in ("*.rbxl", "*.rbxlx"):
        files += glob.glob(os.path.join(OUT, pat))
    files = [f for f in files if os.path.getsize(f) > 256]
    return max(files, key=os.path.getmtime) if files else None


def pending_build():
    """Newest build whose bytes are not in the ledger yet (published or failed)."""
    done = {r.get("sha256") for r in read_ledger()}
    builds = glob.glob(os.path.join(OUT, "*", "place.rbxlx"))
    if not builds:
        for pat in ("*.rbxl", "*.rbxlx"):
            builds += glob.glob(os.path.join(OUT, pat))
    builds = [b for b in builds if os.path.getsize(b) > 256]
    for b in sorted(builds, key=os.path.getmtime, reverse=True):
        if sha256(b) not in done:
            return b
    return None


def do_publish(path, universe, place, as_json=False):
    digest = sha256(path)
    size = os.path.getsize(path)
    name, root_place, owner = game_info(universe)
    place = place or root_place or DEFAULT_PLACE
    uploaded = None
    try:
        uploaded, converted = to_binary(path)
        version = publish(uploaded, universe, place)
        ok = bool(version)
        err = ""
    except urllib.error.HTTPError as e:
        version, ok = None, False
        err = f"HTTP {e.code} {e.read()[:200].decode('utf-8', 'replace')}"
    except Exception as e:  # noqa: BLE001
        version, ok = None, False
        err = f"{type(e).__name__}: {e}"

    link = f"https://www.roblox.com/games/{place}/" + (name.replace(" ", "-") if name else "")
    row = {"ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "file": path, "sha256": digest, "bytes": size, "ok": ok,
           "uploaded_file": uploaded or "",
           "universe": universe, "place": place, "version": version,
           "name": name, "owner": owner, "url": link if ok else "", "error": err}
    os.makedirs(OUT, exist_ok=True)
    with open(LEDGER, "a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")
    if as_json:
        print(json.dumps(row))
    elif ok:
        print(f"published {os.path.basename(path)} ({size} bytes) -> version {version}")
        print(f"link: {link}")
    else:
        print(f"publish FAILED for {os.path.basename(path)}: {err}")
    return ok, row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file")
    ap.add_argument("--pending", action="store_true",
                    help="publish the newest build that is not in the ledger yet")
    ap.add_argument("--newest", action="store_true", help="publish the newest build file")
    ap.add_argument("--universe", default=os.environ.get("ROBLOX_UNIVERSE", DEFAULT_UNIVERSE))
    ap.add_argument("--place", default=os.environ.get("ROBLOX_PLACE", DEFAULT_PLACE))
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    path = a.file
    if a.pending:
        path = pending_build()
        if not path:
            print("nothing pending: every build in out/ is already published")
            return 0
    elif a.newest:
        path = newest_build()
    if not path:
        path = newest_build()
    if not path or not os.path.exists(path):
        print("no build file found in out/", file=sys.stderr)
        return 2

    ok, row = do_publish(path, a.universe, a.place, a.json)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
