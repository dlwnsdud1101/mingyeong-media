# 비공개(예약) 영상만 지우기: python yt/delete.py kr "id1,id2"
import json, os, sys, urllib.parse, urllib.request
CH, IDS = sys.argv[1], [x for x in sys.argv[2].split(",") if x]
FORCE = any(x.startswith("+") for x in IDS); IDS = [x.lstrip("+") for x in IDS]  # +ID: 공개 영상도 지움
DRY = os.environ.get("DRY_RUN") == "1"
def req(url, data=None, h=None, method=None):
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h or {}, method=method), timeout=60) as r:
        b = r.read(); return json.loads(b) if b else {}
tok = req("https://oauth2.googleapis.com/token", urllib.parse.urlencode(dict(client_id=os.environ["YT_CLIENT_ID"],
    client_secret=os.environ["YT_CLIENT_SECRET"], refresh_token=os.environ["YT_REFRESH_" + CH.upper()], grant_type="refresh_token")).encode())["access_token"]
H = {"Authorization": "Bearer " + tok}; A = "https://www.googleapis.com/youtube/v3/"
for v in req(A + "videos?part=snippet,status&id=" + ",".join(IDS), h=H)["items"]:
    st = v["status"]
    if st["privacyStatus"] != "private" and not FORCE:
        print("건너뜀(공개됨):", v["id"], v["snippet"]["title"][:30]); continue
    print("지움:" if not DRY else "지울 것:", v["id"], st.get("publishAt"), v["snippet"]["title"][:30])
    if not DRY: req(A + "videos?id=" + v["id"], h=H, method="DELETE")
