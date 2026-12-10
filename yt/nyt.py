# 띠 영상 '신년운세' 썸네일·제목 바꾸기. yt/nyt/queue.json 순서대로, 할당량이 끝나면 멈추고 남은 것은 다음 실행에.
import json, os, re, urllib.parse, urllib.request
DRY = os.environ.get("DRY_RUN") == "1"
Q = "yt/nyt/queue.json"; q = json.load(open(Q))
class Quota(Exception): pass
def call(method, url, data=None, h=None):
    r = urllib.request.Request(url, data=data, method=method, headers=h or {})
    try:
        with urllib.request.urlopen(r, timeout=120) as x: return json.loads(x.read() or b"{}")
    except urllib.error.HTTPError as e:
        b = e.read().decode()[:400]
        if e.code == 403 and "quota" in b.lower(): raise Quota(b)
        print("HTTP", e.code, b); return None
def newtitle(ch, t):
    if ch == "kr":
        if "신년운세" in t: return None
        n = t.replace("2027년 정미년 운세", "2027 신년운세", 1)
        if n == t: n = t.replace("2027년 정미년", "2027 신년운세", 1)
    elif ch == "jp":
        if "新年運勢" in t: return None
        n = t.replace("の2027年丁未年は", "の2027年新年運勢、", 1)
        if n == t: n = t.replace("2027年丁未年", "2027年新年運勢", 1)
    else:
        if "新年運勢" in t: return None
        n = re.sub(r"^屬(.)2027運勢｜", r"屬\g<1>2027新年運勢｜", t, count=1)
    if n == t: return None
    while len(n) > 100 and " #" in n: n = n[:n.rfind(" #")]
    return n
TOK = {}
def tok(ch):
    if ch not in TOK:
        TOK[ch] = call("POST", "https://oauth2.googleapis.com/token", urllib.parse.urlencode(dict(client_id=os.environ["YT_CLIENT_ID"],
            client_secret=os.environ["YT_CLIENT_SECRET"], refresh_token=os.environ["YT_REFRESH_" + ch.upper()], grant_type="refresh_token")).encode())["access_token"]
    return {"Authorization": "Bearer " + TOK[ch]}
A = "https://www.googleapis.com/youtube/v3/"
done = 0
try:
    while q:
        j = q[0]; H = tok(j["ch"])
        if j.get("retitle"):
            v = call("GET", A + f"videos?part=snippet&id={j['id']}", h=H)["items"][0]; s = v["snippet"]; nt = newtitle(j["ch"], s["title"])
            print(j["ch"], j["id"], "제목", s["title"], "=>", nt)
            if nt and not DRY:
                body = {"id": j["id"], "snippet": {k: s[k] for k in ("title", "description", "categoryId", "tags", "defaultLanguage", "defaultAudioLanguage") if k in s}}
                body["snippet"]["title"] = nt
                call("PUT", A + "videos?part=snippet", json.dumps(body).encode(), {**H, "Content-Type": "application/json"})
            j["retitle"] = False
        if j.get("thumb") and not DRY:
            r = call("POST", f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={j['id']}", open(j["thumb"], "rb").read(), {**H, "Content-Type": "image/jpeg"})
            print(j["ch"], j["id"], "썸네일", "성공" if r else "실패")
            os.remove(j["thumb"])
        q.pop(0); done += 1
        if DRY and done >= 12: break
        if done >= int(os.environ.get("LIMIT", "70")): break
except Quota as e:
    print("할당량 끝, 남은", len(q), "편은 다음 실행에:", str(e)[:120])
if not DRY:
    if q: json.dump(q, open(Q, "w"), ensure_ascii=False, indent=0)
    elif os.path.exists(Q): os.remove(Q)
print("이번에", done, "편, 남은", len(q))
