# 2027 시리즈 제목에 정미년 넣기: python yt/retitle2027.py kr|jp|tw
import json, os, re, sys, urllib.parse, urllib.request
CH = sys.argv[1]; DRY = os.environ.get("DRY_RUN") == "1"
def req(method, url, body=None, headers=None):
    r = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(r, timeout=60) as x: return json.loads(x.read() or b"{}")
    except urllib.error.HTTPError as e: raise SystemExit(f"API 오류 {e.code}: {e.read().decode()[:400]}")
tok = req("POST", "https://oauth2.googleapis.com/token", urllib.parse.urlencode(dict(
    client_id=os.environ["YT_CLIENT_ID"], client_secret=os.environ["YT_CLIENT_SECRET"],
    refresh_token=os.environ["YT_REFRESH_" + CH.upper()], grant_type="refresh_token")).encode())["access_token"]
H = {"Authorization": "Bearer " + tok}; API = "https://www.googleapis.com/youtube/v3/"
RULE = {"kr": (r"(?<!#)2027년(?! 정미년)", "2027년 정미년", "정미"),
        "jp": (r"(?<!#)2027年(?!丁未)", "2027年丁未年", "丁未"),
        "tw": (r"(?<![#\d])2027年", "2027丁未年", "丁未")}[CH]
ADD = {"kr": " 2027년 정미년", "jp": "の2027年丁未年", "tw": "，2027丁未年"}[CH]
def fix(t):
    if RULE[2] in t or "#2027" not in t: return None
    if re.search(RULE[0], t): t = re.sub(RULE[0], RULE[1], t, count=1)
    else: j = t.index(" #"); t = t[:j] + ADD + t[j:]
    while len(t) > 100 and "#" in t: t = t[:t.rfind("#")].rstrip()
    return t
up = req("GET", API + "channels?part=contentDetails&mine=true", headers=H)["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
ids, pt = [], ""
while True:
    p = req("GET", API + f"playlistItems?part=contentDetails&maxResults=50&playlistId={up}" + (f"&pageToken={pt}" if pt else ""), headers=H)
    ids += [i["contentDetails"]["videoId"] for i in p["items"]]; pt = p.get("nextPageToken")
    if not pt: break
n = 0
for i in range(0, len(ids), 50):
    for v in req("GET", API + "videos?part=snippet&id=" + ",".join(ids[i:i+50]), headers=H)["items"]:
        s = v["snippet"]; nt = fix(s["title"])
        if not nt: continue
        n += 1; print(v["id"], "|", s["title"], "=>", nt)
        if DRY: continue
        body = {"id": v["id"], "snippet": {k: s[k] for k in ("title", "description", "categoryId", "tags", "defaultLanguage", "defaultAudioLanguage") if k in s}}
        body["snippet"]["title"] = nt
        req("PUT", API + "videos?part=snippet", json.dumps(body).encode(), {**H, "Content-Type": "application/json"})
print("모두", n, "편")
