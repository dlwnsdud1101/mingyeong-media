# 예약된 비공개 영상을 새 파일로 바꿔 올리기: 옛 영상의 제목·설명·태그·예약시각·재생목록을 그대로 옮긴다. 옛 영상은 예약만 풀어 비공개로 남긴다(DELETE_OLD=1이면 지움).
# yt/<ch>/replace.json: [{"old": "ID", "video": "경로", "thumb": "경로", "desc_sub": [["옛","새"],...]}]
import json, os, sys, glob, urllib.parse, urllib.request
from ready import wait_ready
CH = sys.argv[1]; DRY = os.environ.get("DRY_RUN", "1") == "1"
P = f"yt/{CH}/replace.json"
if not os.path.exists(P): sys.exit(0)
def call(url, data=None, h=None, method=None):
    r = urllib.request.Request(url, data=data, headers=h or {}, method=method)
    try:
        with urllib.request.urlopen(r, timeout=900) as x:
            b = x.read(); return x.status, dict(x.headers), (json.loads(b) if b else {})
    except urllib.error.HTTPError as e:
        print("HTTP", e.code, e.read()[:300]); raise
tok = call("https://oauth2.googleapis.com/token", urllib.parse.urlencode(dict(client_id=os.environ["YT_CLIENT_ID"],
    client_secret=os.environ["YT_CLIENT_SECRET"], refresh_token=os.environ["YT_REFRESH_" + CH.upper()], grant_type="refresh_token")).encode())[2]["access_token"]
A = "https://www.googleapis.com/youtube/v3/"; H = {"Authorization": "Bearer " + tok}
J = {**H, "Content-Type": "application/json; charset=UTF-8"}
done_p = f"yt/{CH}/replace_done.json"; done = json.load(open(done_p)) if os.path.exists(done_p) else {}
pls = call(A + "playlists?part=snippet&mine=true&maxResults=50", h=H)[2].get("items", [])
MEM = {}
def members(pid):   # 재생목록 안의 영상 전부(50편이 넘어도)
    if pid not in MEM:
        MEM[pid], t = set(), ""
        while t is not None:
            r = call(A + f"playlistItems?part=contentDetails&maxResults=50&playlistId={pid}&pageToken={t}", h=H)[2]
            MEM[pid] |= {i["contentDetails"]["videoId"] for i in r.get("items", [])}; t = r.get("nextPageToken")
    return MEM[pid]
thumbs = []   # 영상 처리가 끝난 뒤에 넣는다
for job in json.load(open(P, encoding="utf-8")):
    old = job["old"]
    if old in done: continue
    v = call(A + f"videos?part=snippet,status&id={old}", h=H)[2]["items"]
    if not v: print("없음:", old); continue
    v = v[0]; sn, st = v["snippet"], v["status"]
    if st["privacyStatus"] != "private": print("비공개 아님, 건너뜀:", old); continue
    inpl = [p["id"] for p in pls if old in members(p["id"])]
    if not inpl and job.get("playlistAny"):
        inpl = [p["id"] for p in pls if job["playlistAny"] in p["snippet"]["title"]][:1]
    print("  재생목록:", [p["snippet"]["title"] for p in pls if p["id"] in inpl] or ["못 찾음"] + [p["snippet"]["title"] for p in pls])
    desc = sn.get("description", "")
    for a, b in job.get("desc_sub", []):
        assert desc.count(a) == 1, (old, a); desc = desc.replace(a, b)
    print(old, st.get("publishAt"), sn["title"][:40], "재생목록", len(inpl))
    if DRY: continue
    snip = {k: sn[k] for k in ("title", "tags", "categoryId", "defaultLanguage", "defaultAudioLanguage") if k in sn}
    snip["description"] = desc
    meta = {"snippet": snip, "status": {"privacyStatus": "private", "publishAt": job.get("publishAt", st["publishAt"]), "selfDeclaredMadeForKids": False}}
    vp = job["video"]
    if not os.path.exists(vp):
        with open(vp, "wb") as w:
            for part in sorted(glob.glob(vp + ".p*")): w.write(open(part, "rb").read())
    data = open(vp, "rb").read()
    _, hd, _ = call(A.replace("/youtube/", "/upload/youtube/") + "videos?uploadType=resumable&part=snippet,status", json.dumps(meta).encode(),
                    {**J, "X-Upload-Content-Type": "video/*", "X-Upload-Content-Length": str(len(data))}, "POST")
    loc = hd.get("Location") or hd.get("location")
    new = call(loc, data, {**H, "Content-Type": "video/*"}, "PUT")[2]["id"]
    if job.get("thumb"): thumbs.append((new, job["thumb"]))
    for pid in inpl:
        call(A + "playlistItems?part=snippet", json.dumps({"snippet": {"playlistId": pid, "resourceId": {"kind": "youtube#video", "videoId": new}}}).encode(), J, "POST")
    if job.get("srt"):   # 자막 파일(실패해도 교체는 계속)
        try:
            bd = "srtpart7"; md = json.dumps({"snippet": {"videoId": new, "language": job["lang"], "name": job["srtName"], "isDraft": False}})
            body = (f"--{bd}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{md}\r\n--{bd}\r\nContent-Type: application/octet-stream\r\n\r\n").encode() + open(job["srt"], "rb").read() + f"\r\n--{bd}--\r\n".encode()
            call("https://www.googleapis.com/upload/youtube/v3/captions?part=snippet&uploadType=multipart", body, {**H, "Content-Type": "multipart/related; boundary=" + bd}, "POST"); print("  자막 올림")
        except Exception as e: print("  자막 실패", e)
    if os.environ.get("DELETE_OLD") == "1":
        call(A + f"videos?id={old}", None, H, "DELETE")
    else:  # 지우지 않고 예약만 풀어 비공개로 남긴다(되돌릴 수 있음)
        call(A + "videos?part=status", json.dumps({"id": old, "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False}}).encode(), J, "PUT")
    done[old] = new; json.dump(done, open(done_p, "w"), indent=1)
    print("바꿈:", old, "→", new, st["publishAt"])
for new, th in thumbs:
    ok = wait_ready(new, tok)
    try:
        call(f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={new}", open(th, "rb").read(), {**H, "Content-Type": "image/jpeg"}, "POST")
        print("썸네일 넣음", new, "" if ok else "(처리 확인 전이라 다시 넣어야 할 수 있음)")
    except Exception as e: print("썸네일 실패", new, e)
