#!/usr/bin/env python3
"""Upload a video to YouTube.
Usage: upload.py VIDEO.mp4 META.json
META keys: title, description, tags[], privacyStatus, optional publishAt

Auth (never commit these):
  - Env YOUTUBE_CLIENT_SECRET (OAuth client secret)
  - client_id.txt and token.json beside this script, or
    YOUTUBE_CLIENT_ID and a token.json that includes refresh_token
  See client_id.example and token.example.json
"""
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
video, meta = sys.argv[1], json.load(open(sys.argv[2]))
status = {
    "privacyStatus": meta.get("privacyStatus", "public"),
    "selfDeclaredMadeForKids": False,
    "containsSyntheticMedia": True,
}
if meta.get("publishAt"):
    status.update(privacyStatus="private", publishAt=meta["publishAt"])
body = json.dumps({
    "snippet": {
        "title": meta["title"],
        "description": meta["description"],
        "tags": meta.get("tags", []),
        "categoryId": str(meta.get("categoryId", "25")),
    },
    "status": status,
}).encode()
size = os.path.getsize(video)
req = urllib.request.Request(
    "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
    data=body, method="POST",
    headers={
        "Authorization": "Bearer " + at,
        "Content-Type": "application/json; charset=UTF-8",
        "X-Upload-Content-Type": "video/mp4",
        "X-Upload-Content-Length": str(size),
    },
)
loc = urllib.request.urlopen(req).headers["Location"]
req = urllib.request.Request(loc, data=open(video, "rb").read(), method="PUT",
                             headers={"Content-Type": "video/mp4"})
r = json.load(urllib.request.urlopen(req))
print(json.dumps({
    "id": r["id"],
    "url": "https://www.youtube.com/shorts/" + r["id"],
    "privacy": r["status"]["privacyStatus"],
    "uploadStatus": r["status"].get("uploadStatus"),
}))
