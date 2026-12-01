# 쇼츠에 안내 댓글 달기(롱폼·무료 사주·강의 글 링크)
# python yt/comment.py kr [영상ID]   (영상ID를 주면 그 영상 하나만)
import json, os, re, sys, urllib.parse, urllib.request
CH = sys.argv[1]; ONLY = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] else None
DRY = os.environ.get("DRY_RUN") == "1"
LANG = {"kr": "ko", "jp": "ja", "tw": "zh-tw", "en": "en", "es": "es", "vi": "vi", "th": "th"}[CH]
# 주제: (쇼츠 제목에서 찾을 말들, 롱폼 제목에서 찾을 말들, 강의 글 id)
TOPICS = [
    ("dohwa", ["도화", "桃花", "Peach Blossom", "Flor de Durazno", "Đào Hoa", "ดอกท้อ"], "taohua"),
    ("yima", ["역마", "駅馬", "驛馬", "Traveling Horse", "Caballo Viajero", "Dịch Mã", "ม้าเดินทาง"], "yima"),
    ("gwan", ["관성", "관살", "官星", "官殺", "Officer Star", "Estrellas Oficiales", "sao Quan", "ดาวขุนนาง"], "guanxing"),
    ("jae", ["재성", "財星", "Wealth Star"], "caixing"),
    ("fate", ["운명의비밀", "운명의 비밀", "運命の秘密", "命運的祕密", "Secret of Destiny", "born to be king"], None),
    ("gaeun", ["개운", "開運"], None),
    ("tti", ["2027년 운세", "2027년운세", "2027年運勢", "2027運勢", "2027 운세"], "sewoon"),
]
TXT = {
 "ko": ("더 자세한 10분 강의 → {u}", "내 사주 무료로 보기 → https://myeonggyeong.com/ko", "강의 글로 읽기 → {u}"),
 "ja": ("詳しい10分講義はこちら → {u}", "自分の命式を無料でチェック → https://myeonggyeong.com/ja", "講義を文章で読む → {u}"),
 "zh-tw": ("更詳細的十分鐘講解 → {u}", "免費看自己的八字 → https://myeonggyeong.com/zh-tw", "閱讀文字版講義 → {u}"),
 "en": ("Full 10-minute lesson → {u}", "See your own chart for free → https://myeonggyeong.com/en", "Read the lesson → {u}"),
 "es": ("Clase completa de 10 minutos → {u}", "Mira tu carta gratis → https://myeonggyeong.com/es", "Lee la lección → {u}"),
 "vi": ("Bài giảng 10 phút đầy đủ → {u}", "Xem lá số của bạn miễn phí → https://myeonggyeong.com/vi", "Đọc bài giảng → {u}"),
 "th": ("ชมบทเรียนเต็ม 10 นาที → {u}", "ดูดวงของคุณฟรี → https://myeonggyeong.com/th", "อ่านบทเรียน → {u}"),
}[LANG]
def req(url, data=None, h=None):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h or {}), timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise SystemExit(f"API 오류 {e.code}: {e.read().decode()[:500]}")
tok = req("https://oauth2.googleapis.com/token", urllib.parse.urlencode(dict(client_id=os.environ["YT_CLIENT_ID"],
    client_secret=os.environ["YT_CLIENT_SECRET"], refresh_token=os.environ["YT_REFRESH_" + CH.upper()], grant_type="refresh_token")).encode())["access_token"]
H = {"Authorization": "Bearer " + tok}; A = "https://www.googleapis.com/youtube/v3/"
up = req(A + "channels?part=contentDetails&mine=true", h=H)["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
ids, pt = [], ""
while True:
    p = req(A + f"playlistItems?part=contentDetails&maxResults=50&playlistId={up}" + (f"&pageToken={pt}" if pt else ""), h=H)
    ids += [i["contentDetails"]["videoId"] for i in p["items"]]; pt = p.get("nextPageToken")
    if not pt: break
vids = []
for i in range(0, len(ids), 50):
    vids += req(A + "videos?part=snippet,status,contentDetails&id=" + ",".join(ids[i:i+50]), h=H)["items"]
def secs(d):
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d); h, mi, s = (int(x or 0) for x in m.groups()); return h*3600+mi*60+s
def topic(title):
    for key, words, lid in TOPICS:
        if any(w in title for w in words): return key, lid
    return None, None
longs, waiting = {}, set()
for v in vids:
    if secs(v["contentDetails"]["duration"]) > 180 and v["status"]["privacyStatus"] != "public":
        k, _ = topic(v["snippet"]["title"])
        if k: waiting.add(k)
for v in vids:
    if secs(v["contentDetails"]["duration"]) > 180 and v["status"]["privacyStatus"] == "public":
        k, _ = topic(v["snippet"]["title"])
        if k and k not in longs: longs[k] = v["id"]
print("롱폼 연결:", longs)
spath = f"yt/{CH}/comments.json"
done = json.load(open(spath, encoding="utf-8")) if os.path.exists(spath) else {}
n = 0
for v in vids:
    if secs(v["contentDetails"]["duration"]) > 180: continue
    if ONLY and v["id"] != ONLY: continue
    if v["id"] in done: continue
    if v["status"]["privacyStatus"] != "public": continue
    k, lid = topic(v["snippet"]["title"])
    if k in waiting and k not in longs:
        print("  롱폼 공개 뒤로 미룸:", v["id"], v["snippet"]["title"][:30]); continue
    lines = []
    if k in longs: lines.append(TXT[0].format(u="https://youtu.be/" + longs[k]))
    lines.append(TXT[1])
    if LANG in ("ko", "ja", "zh-tw", "en"): lines.append(TXT[2].format(u=f"https://myeonggyeong.com/{LANG}/lectures" + (f"/{lid}" if lid else "")))
    text = "\n".join(lines)
    print("---", v["id"], v["status"]["privacyStatus"], v["snippet"]["title"][:40]); print(text)
    n += 1
    if DRY: continue
    r = req(A + "commentThreads?part=snippet", json.dumps({"snippet": {"videoId": v["id"], "topLevelComment": {"snippet": {"textOriginal": text}}}}).encode(),
            {**H, "Content-Type": "application/json"})
    done[v["id"]] = r["id"]; print("  달음:", r["id"])
    json.dump(done, open(spath, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("모두", n, "편")
