# 이미 올린 영상에 빠진 자막을 넣고, 설명에 본편 주소 줄을 넣는다: python yt/finish.py kr
# yt/<ch>/finish.json {"captions": [{"id","srt","lang","name"}], "desc": {"ids": [], "before": "이 글자로 시작하는 줄 앞에", "add": "넣을 줄"}}
# 이미 들어 있으면 건너뛰므로 다시 돌려도 된다
import json, os, sys, urllib.parse, urllib.request
CH = sys.argv[1]; P = f"yt/{CH}/finish.json"
if not os.path.exists(P): sys.exit(0)
J = json.load(open(P, encoding="utf-8")); A = "https://www.googleapis.com/youtube/v3/"
def req(m, url, body=None, h=None):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=body, method=m, headers=h or {}), timeout=120) as x:
            return json.loads(x.read() or b"{}")
    except urllib.error.HTTPError as e:
        raise SystemExit(f"{CH} API 오류 {e.code}: {e.read().decode()[:500]}")
tok = req("POST", "https://oauth2.googleapis.com/token", urllib.parse.urlencode(dict(client_id=os.environ["YT_CLIENT_ID"],
    client_secret=os.environ["YT_CLIENT_SECRET"], refresh_token=os.environ["YT_REFRESH_" + CH.upper()], grant_type="refresh_token")).encode())["access_token"]
H = {"Authorization": "Bearer " + tok}
for c in J.get("captions", []):
    have = [i["snippet"]["language"] for i in req("GET", A + "captions?part=snippet&videoId=" + c["id"], h=H).get("items", []) if i["snippet"].get("trackKind") != "asr"]
    if c["lang"] in have: print(CH, "자막 이미 있음", c["id"]); continue
    b = "srtpart7"; md = json.dumps({"snippet": {"videoId": c["id"], "language": c["lang"], "name": c["name"], "isDraft": False}})
    body = f"--{b}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{md}\r\n--{b}\r\nContent-Type: application/octet-stream\r\n\r\n".encode() + open(c["srt"], "rb").read() + f"\r\n--{b}--\r\n".encode()
    req("POST", "https://www.googleapis.com/upload/youtube/v3/captions?part=snippet&uploadType=multipart", body, {**H, "Content-Type": "multipart/related; boundary=" + b})
    print(CH, "자막 올림", c["id"])
D = J.get("desc")
if D:
    for v in req("GET", A + "videos?part=snippet&id=" + ",".join(D["ids"]), h=H)["items"]:
        s = v["snippet"]; d = s.get("description", "")
        if D["add"] in d: print(CH, "주소 이미 있음", v["id"]); continue
        if d.count("\n" + D["before"]) != 1: print(CH, "넣을 자리 없음", v["id"]); continue
        sn = {k: s[k] for k in ("title", "categoryId", "tags", "defaultLanguage", "defaultAudioLanguage") if k in s}
        sn["description"] = d.replace("\n" + D["before"], "\n" + D["add"] + "\n" + D["before"])
        req("PUT", A + "videos?part=snippet", json.dumps({"id": v["id"], "snippet": sn}).encode(), {**H, "Content-Type": "application/json"})
        print(CH, "주소 넣음", v["id"], s["title"][:40])
