"""Publish a generated .rbxlx to Roblox with the Open Cloud API.

Needs an API key from https://create.roblox.com/credentials (Open Cloud):
  - add the IP allowlist entry for this machine (or leave empty while testing)
  - scopes: universe.place:write, universe:read  (and asset:read if uploading icons)
Then:
    set ROBLOX_API_KEY=...   (or --key)
    python opencloud_publish.py --universe 123456 --place 654321 --file out/super_dash.rbxlx

A new place can be created headless too:
    POST https://apis.roblox.com/universes/v1/places/{placeId}/versions
The game must already exist once (created in the Creator Dashboard or Studio);
after that every release is a single API call, no Studio, no GUI.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request

API = "https://apis.roblox.com/universes/v1/{universe}/places/{place}/versions?versionType=Published"


def publish(key, universe, place, path):
    url = API.format(universe=universe, place=place)
    with open(path, "rb") as f:
        body = f.read()
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("x-api-key", key)
    req.add_header("Content-Type", "application/octet-stream")
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
            print("published", json.dumps(data)[:200])
            version = data.get("versionNumber")
            print(f"universe {universe} place {place} version {version}")
            print(f"https://www.roblox.com/games/{place}")
            return 0
    except urllib.error.HTTPError as e:
        print("HTTP", e.code, e.read().decode("utf-8", "replace")[:400])
        return 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--universe", required=True)
    ap.add_argument("--place", required=True)
    ap.add_argument("--file", required=True)
    ap.add_argument("--key", default=os.environ.get("ROBLOX_API_KEY", ""))
    a = ap.parse_args()
    if not a.key:
        sys.exit("no API key: set ROBLOX_API_KEY or pass --key")
    sys.exit(publish(a.key, a.universe, a.place, a.file))
