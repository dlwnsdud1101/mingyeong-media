# 어느 시각 이후 예약된 영상만 며칠씩 미루기: python yt/shift.py kr 2026-12-16T00:00:00Z 4
import json, os, sys, urllib.parse, urllib.request
import datetime as D
CH, FROM, DAYS = sys.argv[1], sys.argv[2], int(sys.argv[3])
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
        if v["status"].get("publishAt") and v["status"]["privacyStatus"] == "private" and v["status"]["publishAt"] >= FROM:
            sched.append(v)
sched.sort(key=lambda v: v["status"]["publishAt"])
print(CH, FROM, "이후 예약", len(sched), "편 →", DAYS, "일 뒤로")
for v in sched:
    st = v["status"]
    t = (D.datetime.fromisoformat(st["publishAt"].replace("Z", "+00:00")) + D.timedelta(days=DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(" ", st["publishAt"], "→", t, v["snippet"]["title"][:40])
    if DRY: continue
    body = {"id": v["id"], "status": {"privacyStatus": "private", "publishAt": t,
            "selfDeclaredMadeForKids": st.get("selfDeclaredMadeForKids", False),
            "embeddable": st.get("embeddable", True), "license": st.get("license", "youtube"),
            "publicStatsViewable": st.get("publicStatsViewable", True)}}
    r = req(A + "videos?part=status", json.dumps(body).encode(), {**H, "Content-Type": "application/json"}, "PUT")
    print("    확인:", r["status"].get("publishAt"))
