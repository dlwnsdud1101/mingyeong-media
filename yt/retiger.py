# 범띠 → 호랑이띠: python yt/retiger.py kr  (DRY_RUN=1이면 찾기만)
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
import re as _re
def dedup(text):
    out=[]
    for line in text.split("\n"):
        seen=set(); toks=[]
        for t in line.split(" "):
            if t.startswith("#") and t in seen: continue
            if t.startswith("#"): seen.add(t)
            toks.append(t)
        out.append(" ".join(toks))
    return "\n".join(out)
up = req("GET", API + "channels?part=contentDetails&mine=true", headers=H)["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
ids, pt = [], ""
while True:
    p = req("GET", API + f"playlistItems?part=contentDetails&maxResults=50&playlistId={up}" + (f"&pageToken={pt}" if pt else ""), headers=H)
    ids += [i["contentDetails"]["videoId"] for i in p["items"]]; pt = p.get("nextPageToken")
    if not pt: break
n = 0
for i in range(0, len(ids), 50):
    for v in req("GET", API + "videos?part=snippet&id=" + ",".join(ids[i:i+50]), headers=H)["items"]:
        s = v["snippet"]
        if not any("범띠" in x for x in [s["title"], s.get("description", "")] + s.get("tags", [])): continue
        t = dedup(s["title"].replace("범띠", "호랑이띠"))
        while len(t) > 100 and "#" in t: t = t[:t.rfind("#")].rstrip()
        d = dedup(s.get("description", "").replace("범띠", "호랑이띠"))
        tg = []
        for x in s.get("tags", []):
            x = x.replace("범띠", "호랑이띠")
            if x not in tg: tg.append(x)
        n += 1; print(v["id"], "|", s["title"], "=>", t, "| 설명", s.get("description","").count("범띠"), "곳")
        if DRY: continue
        body = {"id": v["id"], "snippet": {k: s[k] for k in ("title", "description", "categoryId", "tags", "defaultLanguage", "defaultAudioLanguage") if k in s}}
        body["snippet"].update(title=t, description=d)
        if tg: body["snippet"]["tags"] = tg
        req("PUT", API + "videos?part=snippet", json.dumps(body).encode(), {**H, "Content-Type": "application/json"})
print("모두", n, "편")
