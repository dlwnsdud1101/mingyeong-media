# 대만 띠 운세 제목을 검색어 먼저로: "屬羊2027運勢｜1967年生，丁未年..."  python yt/retitle_tw_search.py  (DRY_RUN=1이면 보기만)
import json, os, re, sys, urllib.parse, urllib.request
def newtitle(t):
    m = re.search(r"#屬(.)", t)
    if not m or "2027" not in t: return None
    z = m.group(1); key = f"屬{z}2027運勢｜"
    if t.startswith(key): return None
    j = t.find(" #"); body, tags = (t[:j], t[j:]) if j >= 0 else (t, "")
    if body.startswith(f"屬{z}2027"):
        body = re.sub(rf"^屬{z}2027(丁未)?年", "丁未年", body)
    elif body.startswith("2027丁未年 "):
        body = "丁未年" + re.sub(rf"^2027丁未年 屬{z} ", "", body)
    else:
        body = body.replace(f"屬{z}，", "，", 1) if f"年生屬{z}，" in body else body
        body = re.sub(r"，2027丁未年$", "", body)
        body = re.sub(r"的2027，", "，", body, count=1)
        body = re.sub(r"2027(丁未)?年", "丁未年", body, count=1)
    nt = key + body + tags
    while len(nt) > 100 and "#" in nt: nt = nt[:nt.rfind("#")].rstrip()
    return nt
if __name__ == "__main__":
    DRY = os.environ.get("DRY_RUN") == "1"
    def req(method, url, body=None, headers=None):
        r = urllib.request.Request(url, data=body, method=method, headers=headers or {})
        try:
            with urllib.request.urlopen(r, timeout=60) as x: return json.loads(x.read() or b"{}")
        except urllib.error.HTTPError as e: raise SystemExit(f"API 오류 {e.code}: {e.read().decode()[:400]}")
    tok = req("POST", "https://oauth2.googleapis.com/token", urllib.parse.urlencode(dict(
        client_id=os.environ["YT_CLIENT_ID"], client_secret=os.environ["YT_CLIENT_SECRET"],
        refresh_token=os.environ["YT_REFRESH_TW"], grant_type="refresh_token")).encode())["access_token"]
    H = {"Authorization": "Bearer " + tok}; API = "https://www.googleapis.com/youtube/v3/"
    up = req("GET", API + "channels?part=contentDetails&mine=true", headers=H)["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, pt = [], ""
    while True:
        p = req("GET", API + f"playlistItems?part=contentDetails&maxResults=50&playlistId={up}" + (f"&pageToken={pt}" if pt else ""), headers=H)
        ids += [i["contentDetails"]["videoId"] for i in p["items"]]; pt = p.get("nextPageToken")
        if not pt: break
    n = 0
    for i in range(0, len(ids), 50):
        for v in req("GET", API + "videos?part=snippet,status&id=" + ",".join(ids[i:i+50]), headers=H)["items"]:
            if v["status"]["privacyStatus"] == "private" and not v["status"].get("publishAt"): continue
            s = v["snippet"]; nt = newtitle(s["title"])
            if not nt: continue
            n += 1; print(v["id"], "|", s["title"], "=>", nt)
            if DRY: continue
            body = {"id": v["id"], "snippet": {k: s[k] for k in ("title", "description", "categoryId", "tags", "defaultLanguage", "defaultAudioLanguage") if k in s}}
            body["snippet"]["title"] = nt
            req("PUT", API + "videos?part=snippet", json.dumps(body).encode(), {**H, "Content-Type": "application/json"})
    print("모두", n, "편")
