# 채널별 영상 목록(공개 상태·예약 시각·길이)
import json, os, sys, urllib.parse, urllib.request
def req(url, data=None, h=None):
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h or {}), timeout=60) as r:
        return json.load(r)
for CH in sys.argv[1:]:
    rt = os.environ.get("YT_REFRESH_" + CH.upper())
    if not rt: continue
    tok = req("https://oauth2.googleapis.com/token", urllib.parse.urlencode(dict(client_id=os.environ["YT_CLIENT_ID"],
        client_secret=os.environ["YT_CLIENT_SECRET"], refresh_token=rt, grant_type="refresh_token")).encode())["access_token"]
    H = {"Authorization": "Bearer " + tok}; A = "https://www.googleapis.com/youtube/v3/"
    chn = req(A + "channels?part=contentDetails,statistics&mine=true", h=H)["items"][0]; up = chn["contentDetails"]["relatedPlaylists"]["uploads"]; cs = chn["statistics"]
    ids, pt = [], ""
    while True:
        p = req(A + f"playlistItems?part=contentDetails&maxResults=50&playlistId={up}" + (f"&pageToken={pt}" if pt else ""), h=H)
        ids += [i["contentDetails"]["videoId"] for i in p["items"]]; pt = p.get("nextPageToken")
        if not pt: break
    rows = []
    for i in range(0, len(ids), 50):
        for v in req(A + "videos?part=snippet,status,contentDetails,statistics&id=" + ",".join(ids[i:i+50]), h=H)["items"]:
            s = v["status"]
            rows.append((s.get("publishAt") or v["snippet"]["publishedAt"], s["privacyStatus"], v["contentDetails"]["duration"], "조회"+v.get("statistics",{}).get("viewCount","0")+" 좋아요"+v.get("statistics",{}).get("likeCount","0")+" 댓글"+v.get("statistics",{}).get("commentCount","0"), v["id"], v["snippet"]["title"][:50]))
    rows.sort()
    print(f"=== {CH} {len(rows)}편 구독{cs.get('subscriberCount')} 총조회{cs.get('viewCount')}")
    for r in rows: print(" | ".join(r))
