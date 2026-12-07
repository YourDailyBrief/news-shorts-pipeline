#!/usr/bin/env python3
"""Usage: list_recent.py [N] -> recent uploads on the authenticated channel (same auth as upload.py)."""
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
g = lambda u: json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"Authorization": "Bearer " + at})))
up = g("https://www.googleapis.com/youtube/v3/channels?part=contentDetails&mine=true")["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
n = int(sys.argv[1]) if len(sys.argv) > 1 else 25
it = g(f"https://www.googleapis.com/youtube/v3/playlistItems?part=snippet,status&maxResults={n}&playlistId={up}")["items"]
for i in it:
    print(i["snippet"]["resourceId"]["videoId"], i["status"]["privacyStatus"], i["snippet"]["title"])
