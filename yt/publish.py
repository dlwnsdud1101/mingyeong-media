# 예약된 비공개 영상을 바로 공개: python yt/publish.py kr "ID1,ID2"
import json, os, sys, urllib.parse, urllib.request
CH, IDS = sys.argv[1], [x for x in sys.argv[2].split(",") if x]
def req(method, url, body=None, headers=None):
    r = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    with urllib.request.urlopen(r, timeout=60) as x: return json.loads(x.read() or b"{}")
tok = req("POST", "https://oauth2.googleapis.com/token", urllib.parse.urlencode(dict(
    client_id=os.environ["YT_CLIENT_ID"], client_secret=os.environ["YT_CLIENT_SECRET"],
    refresh_token=os.environ["YT_REFRESH_" + CH.upper()], grant_type="refresh_token")).encode())["access_token"]
H = {"Authorization": "Bearer " + tok}; A = "https://www.googleapis.com/youtube/v3/"
for v in req("GET", A + "videos?part=status&id=" + ",".join(IDS), headers=H).get("items", []):
    st = v["status"]
    if st["privacyStatus"] != "private": print("건너뜀(이미", st["privacyStatus"], "):", v["id"]); continue
    body = {"id": v["id"], "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": st.get("selfDeclaredMadeForKids", False),
            "embeddable": st.get("embeddable", True), "license": st.get("license", "youtube"), "publicStatsViewable": st.get("publicStatsViewable", True)}}
    r = req("PUT", A + "videos?part=status", json.dumps(body).encode(), {**H, "Content-Type": "application/json"})
    print("공개:", v["id"], r["status"]["privacyStatus"])
