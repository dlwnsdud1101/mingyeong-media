# 예약된 영상을 순서대로 새 시각에 다시 예약: python yt/reschedule.py kr "2026-11-30T11:45:00Z,2026-12-01T02:45:00Z,..."
import json, os, sys, urllib.parse, urllib.request
CH, TIMES = sys.argv[1], sys.argv[2].split(",")
DRY = os.environ.get("DRY_RUN") == "1"
def req(url, data=None, h=None, method=None):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h or {}, method=method), timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise SystemExit(f"API 오류 {e.code}: {e.read().decode()[:400]}")
tok = req("https://oauth2.googleapis.com/token", urllib.parse.urlencode(dict(client_id=os.environ["YT_CLIENT_ID"],
    client_secret=os.environ["YT_CLIENT_SECRET"], refresh_token=os.environ["YT_REFRESH_" + CH.upper()], grant_type="refresh_token")).encode())["access_token"]
H = {"Authorization": "Bearer " + tok}; A = "https://www.googleapis.com/youtube/v3/"
up = req(A + "channels?part=contentDetails&mine=true", h=H)["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
ids, pt = [], ""
while True:
    p = req(A + f"playlistItems?part=contentDetails&maxResults=50&playlistId={up}" + (f"&pageToken={pt}" if pt else ""), h=H)
    ids += [i["contentDetails"]["videoId"] for i in p["items"]]; pt = p.get("nextPageToken")
    if not pt: break
sched = []
for i in range(0, len(ids), 50):
    for v in req(A + "videos?part=snippet,status&id=" + ",".join(ids[i:i+50]), h=H)["items"]:
        if v["status"].get("publishAt") and v["status"]["privacyStatus"] == "private":
            sched.append(v)
sched.sort(key=lambda v: v["status"]["publishAt"])
print(CH, "예약된 영상", len(sched), "편 / 새 시각", len(TIMES), "개")
for v, t in zip(sched, TIMES):
    st = v["status"]
    print(" ", st["publishAt"], "→", t, v["snippet"]["title"][:40])
    if DRY: continue
    body = {"id": v["id"], "status": {"privacyStatus": "private", "publishAt": t,
            "selfDeclaredMadeForKids": st.get("selfDeclaredMadeForKids", False),
            "embeddable": st.get("embeddable", True), "license": st.get("license", "youtube"),
            "publicStatsViewable": st.get("publicStatsViewable", True)}}
    r = req(A + "videos?part=status", json.dumps(body).encode(), {**H, "Content-Type": "application/json"}, "PUT")
    print("    확인:", r["status"].get("publishAt"))
