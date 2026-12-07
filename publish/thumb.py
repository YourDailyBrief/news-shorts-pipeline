#!/usr/bin/env python3
"""Usage: thumb.py VIDEO_ID IMAGE.png  -> sets a custom thumbnail (same auth as upload.py)."""
import os, sys, json, urllib.parse, urllib.request

D = os.path.dirname(os.path.abspath(__file__))
token_path = os.environ.get("YOUTUBE_TOKEN_FILE", f"{D}/token.json")
cid_path = os.environ.get("YOUTUBE_CLIENT_ID_FILE", f"{D}/client_id.txt")
tok = json.load(open(token_path))
client_id = os.environ.get("YOUTUBE_CLIENT_ID") or open(cid_path).read().strip()
secret = os.environ.get("YOUTUBE_CLIENT_SECRET")
if not secret:
    sys.exit("Set YOUTUBE_CLIENT_SECRET in the environment.")
data = urllib.parse.urlencode({
    "client_id": client_id,
    "client_secret": secret,
    "refresh_token": tok["refresh_token"],
    "grant_type": "refresh_token",
}).encode()
at = json.load(urllib.request.urlopen("https://oauth2.googleapis.com/token", data))["access_token"]
vid, img = sys.argv[1], sys.argv[2]
req = urllib.request.Request(
    f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={vid}",
    data=open(img, "rb").read(), method="POST",
    headers={"Authorization": "Bearer " + at, "Content-Type": "image/png"},
)
try:
    print(urllib.request.urlopen(req).read().decode())
except urllib.error.HTTPError as e:
    print("HTTPError", e.code, e.read().decode())
    sys.exit(1)
