# 유튜브 예약 업로드 (YouTube Data API v3)
# 사용: python yt/upload.py kr   → yt/kr/queue.json 에서 아직 안 올린 항목을 올리고 공개 예약
# 비밀값: YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_<채널> (채널별 로그인 토큰)
import json, os, sys, time, urllib.parse, urllib.request
from ready import wait_ready

CH = sys.argv[1]
DRY = os.environ.get("DRY_RUN") == "1"
LIMIT = int(os.environ.get("LIMIT", "50"))
REFRESH = os.environ.get("YT_REFRESH_" + CH.upper(), "")
if not REFRESH:
    print(CH, "토큰이 없어 건너뜀"); sys.exit(0)

def post(url, data, headers=None, raw=None):
    body = raw if raw is not None else urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(url, data=body, method="POST", headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        raise SystemExit(f"API 오류 {e.code}: {e.read().decode()[:600]}")

_, _, b = post("https://oauth2.googleapis.com/token", dict(
    client_id=os.environ["YT_CLIENT_ID"], client_secret=os.environ["YT_CLIENT_SECRET"],
    refresh_token=REFRESH, grant_type="refresh_token"))
TOKEN = json.loads(b)["access_token"]
AUTH = {"Authorization": "Bearer " + TOKEN}

def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=AUTH), timeout=60) as r:
        return json.load(r)

me = get("https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true")
name = me["items"][0]["snippet"]["title"] if me.get("items") else "?"
print("채널:", name)
# 같은 구글 계정에 채널이 여럿이라, 정해 둔 채널이 아니면 멈춘다
WANT = {"sin": "UCCvrM76a2jLGvMxQIlbjV2w"}.get(CH)   # sin = 신을 철학하다
if WANT and (not me.get("items") or me["items"][0]["id"] != WANT):
    raise SystemExit("다른 채널의 토큰이라 올리지 않음: " + name)

qpath, spath = f"yt/{CH}/queue.json", f"yt/{CH}/done.json"
queue = json.load(open(qpath, encoding="utf-8")) if os.path.exists(qpath) else []
done = json.load(open(spath, encoding="utf-8")) if os.path.exists(spath) else {}
todo = [q for q in queue if q["video"] not in done][:LIMIT]
print("올릴 것:", len(todo))
if DRY:
    for q in todo: print(" -", q["publishAt"], q["title"][:40])
    sys.exit(0)

thumbs = []   # 썸네일은 모두 올린 뒤, 영상 처리가 끝난 것을 확인하고 넣는다
for q in todo:
    meta = {"snippet": {"title": q["title"], "description": q.get("description", ""),
                        "tags": q.get("tags", []), "categoryId": q.get("categoryId", "27"),
                        **({"defaultLanguage": q["lang"], "defaultAudioLanguage": q["lang"]} if q.get("lang") else {})},
            "status": {"privacyStatus": "private", "publishAt": q["publishAt"],
                       "selfDeclaredMadeForKids": False,
                       **({"containsSyntheticMedia": q["synthetic"]} if "synthetic" in q else {})}}
    if q.get("existing"):  # 이미 올라간 영상: 썸네일·재생목록만 마저 처리
        vid = q["existing"]; print("이미 올림:", vid, q["title"][:40])
    elif not os.path.exists(q["video"]):
        import glob
        with open(q["video"], "wb") as w:
            for part in sorted(glob.glob(q["video"] + ".p*")):
                w.write(open(part, "rb").read())
    if not q.get("existing"):
      data = open(q["video"], "rb").read()
      st, hd, _ = post("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
                       None, {**AUTH, "Content-Type": "application/json; charset=UTF-8",
                              "X-Upload-Content-Type": "video/*", "X-Upload-Content-Length": str(len(data))},
                       raw=json.dumps(meta).encode())
      loc = hd.get("Location") or hd.get("location")
      _, _, b = post(loc, None, {**AUTH, "Content-Type": "video/*"}, raw=data)
      vid = json.loads(b)["id"]
      print("올림:", vid, q["publishAt"], q["title"][:40])
    if q.get("thumb"):
        thumbs.append((vid, q["thumb"]))
    if q.get("playlistName") and not q.get("playlist"):
        pls = get("https://www.googleapis.com/youtube/v3/playlists?part=snippet&mine=true&maxResults=50").get("items", [])
        bad = ("쇼츠", "ショート", "短片", "1분", "1分", "一分鐘", "Shorts", "shorts")
        hit = [p for p in pls if q["playlistName"] in p["snippet"]["title"] and not any(b in p["snippet"]["title"] for b in bad)]
        print("  재생목록 후보:", [p["snippet"]["title"] for p in pls])
        if hit:
            q["playlist"] = hit[0]["id"]; print("  재생목록:", hit[0]["snippet"]["title"])
    if q.get("playlistAny") and not q.get("playlist"):
        pls = get("https://www.googleapis.com/youtube/v3/playlists?part=snippet&mine=true&maxResults=50").get("items", [])
        hit = [p for p in pls if q["playlistAny"] in p["snippet"]["title"]]
        if hit: q["playlist"] = hit[0]["id"]; print("  재생목록:", hit[0]["snippet"]["title"])
        else: print("  재생목록 없음:", q["playlistAny"], [p["snippet"]["title"] for p in pls])
    if q.get("playlist"):
        post("https://www.googleapis.com/youtube/v3/playlistItems?part=snippet", None,
             {**AUTH, "Content-Type": "application/json"},
             raw=json.dumps({"snippet": {"playlistId": q["playlist"], "resourceId": {"kind": "youtube#video", "videoId": vid}}}).encode())
    if q.get("srt"):   # 자막 파일(신을 철학하다)
        try:
            bd = "srtpart7"; md = json.dumps({"snippet": {"videoId": vid, "language": q.get("lang", "ko"), "name": q.get("srtName", "한국어"), "isDraft": False}})
            body = (f"--{bd}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{md}\r\n--{bd}\r\nContent-Type: application/octet-stream\r\n\r\n").encode() + open(q["srt"], "rb").read() + f"\r\n--{bd}--\r\n".encode()
            post("https://www.googleapis.com/upload/youtube/v3/captions?part=snippet&uploadType=multipart", None, {**AUTH, "Content-Type": "multipart/related; boundary=" + bd}, raw=body)
            print("  자막 올림")
        except SystemExit as e:
            print("  자막 실패(건너뜀):", str(e)[:160])
    done[q["video"]] = vid
    json.dump(done, open(spath, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    time.sleep(2)
for vid, th in thumbs:
    ok = wait_ready(vid, TOKEN)
    try:
        post(f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={vid}", None,
             {**AUTH, "Content-Type": "image/jpeg"}, raw=open(th, "rb").read())
        print("  썸네일 넣음:", vid, "" if ok else "(처리 확인 전이라 다시 넣어야 할 수 있음)")
    except (SystemExit, OSError) as e:
        print("  썸네일 실패(건너뜀):", vid, str(e)[:120])
