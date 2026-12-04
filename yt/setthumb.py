# 이미 올린 영상의 썸네일만 바꾸기: yt/<ch>/thumbset.json [{"id": "영상ID", "thumb": "경로"}]
import json, os, sys, urllib.parse, urllib.request
CH = sys.argv[1]; P = f"yt/{CH}/thumbset.json"
if not os.path.exists(P): sys.exit(0)
def call(url, data=None, h=None):
    r = urllib.request.Request(url, data=data, headers=h or {})
    try:
        with urllib.request.urlopen(r, timeout=120) as x: return json.loads(x.read() or b"{}")
    except urllib.error.HTTPError as e: print("HTTP", e.code, e.read()[:300]); return None
tok = call("https://oauth2.googleapis.com/token", urllib.parse.urlencode(dict(client_id=os.environ["YT_CLIENT_ID"],
    client_secret=os.environ["YT_CLIENT_SECRET"], refresh_token=os.environ["YT_REFRESH_" + CH.upper()], grant_type="refresh_token")).encode())["access_token"]
for j in json.load(open(P)):
    r = call(f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={j['id']}", open(j["thumb"], "rb").read(),
             {"Authorization": "Bearer " + tok, "Content-Type": "image/jpeg"})
    print(CH, j["id"], "성공" if r else "실패")
os.remove(P)
