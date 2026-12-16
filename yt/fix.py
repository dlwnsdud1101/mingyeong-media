# 채널 영상 제목·설명의 글자 바꾸기: python yt/fix.py tw "찾을글자" "바꿀글자"
import json, os, sys, urllib.parse, urllib.request
CH, FIND, REPL = sys.argv[1], sys.argv[2], sys.argv[3]
DRY = os.environ.get("DRY_RUN") == "1"
ONLY = os.environ.get("ONLY_ID", "").strip()  # 넣으면 그 영상 하나만
def req(method, url, body=None, headers=None):
    r = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(r, timeout=60) as x:
            return json.loads(x.read() or b"{}")
    except urllib.error.HTTPError as e:
        raise SystemExit(f"API 오류 {e.code}: {e.read().decode()[:400]}")
tok = req("POST", "https://oauth2.googleapis.com/token", urllib.parse.urlencode(dict(
    client_id=os.environ["YT_CLIENT_ID"], client_secret=os.environ["YT_CLIENT_SECRET"],
    refresh_token=os.environ["YT_REFRESH_" + CH.upper()], grant_type="refresh_token")).encode())["access_token"]
H = {"Authorization": "Bearer " + tok}
API = "https://www.googleapis.com/youtube/v3/"
up = req("GET", API + "channels?part=contentDetails&mine=true", headers=H)["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
ids, pt = [], ""
while True:
    p = req("GET", API + f"playlistItems?part=contentDetails&maxResults=50&playlistId={up}" + (f"&pageToken={pt}" if pt else ""), headers=H)
    ids += [i["contentDetails"]["videoId"] for i in p["items"]]
    pt = p.get("nextPageToken")
    if not pt: break
n = 0
for i in range(0, len(ids), 50):
    for v in req("GET", API + "videos?part=snippet&id=" + ",".join(ids[i:i+50]), headers=H)["items"]:
        if ONLY and v["id"] != ONLY: continue
        s = v["snippet"]
        if FIND not in s["title"] and FIND not in s.get("description", ""): continue
        n += 1
        print("고칠 영상:", v["id"], s["title"][:60])
        if DRY: continue
        body = {"id": v["id"], "snippet": {k: s[k] for k in ("title", "description", "categoryId", "tags", "defaultLanguage", "defaultAudioLanguage") if k in s}}
        body["snippet"]["title"] = s["title"].replace(FIND, REPL)
        body["snippet"]["description"] = s.get("description", "").replace(FIND, REPL)
        req("PUT", API + "videos?part=snippet", json.dumps(body).encode(), {**H, "Content-Type": "application/json"})
        print("  고침:", body["snippet"]["title"][:60])
print("모두", n, "편")
