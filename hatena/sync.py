"""note(myeonggyeong) 글을 하테나 블로그로 옮긴다 (AtomPub).

- note 공개 API에서 글 목록과 본문을 가져온다.
- 그림은 하테나 포토라이프(Fotolife)에 올리고, 실패하면 note 그림 주소를 그대로 쓴다.
- 기준일(config.cutoff) 이전 글은 하루 slots 시각에 하나씩 예약, 이후 글은 바로 공개.
- 올린 기록은 hatena/done.json (note key -> 하테나 글 주소, 예약 시각).

환경 변수: HATENA_API_KEY (필수), DRY_RUN=1 이면 목록만, LIMIT=최대 편수, ONLY=note key 하나
"""
import base64
import datetime as dt
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from xml.sax.saxutils import escape

ROOT = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
DONE_PATH = os.path.join(ROOT, "done.json")
DONE = json.load(open(DONE_PATH, encoding="utf-8")) if os.path.exists(DONE_PATH) else {}

HID = CFG["hatena_id"]
BLOG = CFG["blog_id"]
NOTE_USER = CFG["note_user"]
KEY = os.environ.get("HATENA_API_KEY", "")
DRY = os.environ.get("DRY_RUN", "0") == "1"
LIMIT = int(os.environ.get("LIMIT") or "100")
ONLY = (os.environ.get("ONLY") or "").strip()
JST = dt.timezone(dt.timedelta(hours=9))
UA = "Mozilla/5.0 (myeonggyeong-hatena-sync)"
ENTRY_URL = f"https://blog.hatena.ne.jp/{HID}/{BLOG}/atom/entry"


def http(url, data=None, headers=None, method=None):
    h = {"User-Agent": UA}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    with urllib.request.urlopen(req, timeout=90) as r:
        return r.status, r.read(), dict(r.headers)


def get_json(url):
    return json.loads(http(url)[1])


def wsse():
    nonce = os.urandom(20)
    created = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    digest = base64.b64encode(hashlib.sha1(nonce + created.encode() + KEY.encode()).digest()).decode()
    return {"X-WSSE": f'UsernameToken Username="{HID}", PasswordDigest="{digest}", '
                      f'Nonce="{base64.b64encode(nonce).decode()}", Created="{created}"'}


def basic():
    return {"Authorization": "Basic " + base64.b64encode(f"{HID}:{KEY}".encode()).decode()}


# ---------- note ----------

def note_list():
    out = []
    for p in range(1, 30):
        j = get_json(f"https://note.com/api/v2/creators/{NOTE_USER}/contents?kind=note&page={p}")
        for c in j["data"]["contents"]:
            out.append({"key": c["key"], "at": c["publishAt"], "name": c["name"]})
        if j["data"].get("isLastPage"):
            break
    out.sort(key=lambda x: x["at"])
    return out


def note_detail(key):
    return get_json(f"https://note.com/api/v3/notes/{key}")["data"]


# ---------- Fotolife ----------

FOTO_CACHE = {}


def img_type(b):
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if b[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "image/webp"
    if b[:3] == b"GIF":
        return "image/gif"
    return "image/png"


def foto_upload(src, title):
    """note 그림을 받아 Fotolife에 올리고 그림 주소를 돌려준다. 실패하면 원래 주소."""
    base = src.split("?")[0]
    if base in FOTO_CACHE:
        return FOTO_CACHE[base]
    url = src
    try:
        b = http(base + "?width=1280")[1]
        ct = img_type(b)
        xml = ('<?xml version="1.0" encoding="utf-8"?>'
               '<entry xmlns="http://purl.org/atom/ns#">'
               f"<title>{escape(title[:60])}</title>"
               f'<content mode="base64" type="{ct}">{base64.b64encode(b).decode()}</content>'
               '<dc:subject xmlns:dc="http://purl.org/dc/elements/1.1/">Hatena Blog</dc:subject>'
               "</entry>")
        st, body, _ = http("https://f.hatena.ne.jp/atom/post", xml.encode("utf-8"),
                           dict(wsse(), **{"Content-Type": "application/x.atom+xml"}), "POST")
        m = re.search(rb"<hatena:imageurl[^>]*>([^<]+)</hatena:imageurl>", body)
        if m:
            url = m.group(1).decode()
        time.sleep(1)
    except Exception as e:  # 실패해도 글은 올린다
        print("   fotolife 실패, note 주소 사용:", e)
    FOTO_CACHE[base] = url
    return url


# ---------- 본문 변환 ----------

def convert(d):
    body = d["body"]
    title = d["name"]
    body = re.sub(r'\s(?:name|id)="[^"]*"', "", body)
    body = body.replace("<figcaption></figcaption>", "")
    # 인용 상자: figure 껍데기 벗기기
    body = re.sub(r"<figure>\s*(<blockquote>[\s\S]*?</blockquote>)\s*</figure>", r"\1", body)

    # note 팔로우 그림(바로 뒤가 Android 링크)은 뺀다
    def drop_follow(m):
        after = re.sub(r"<[^>]+>", "", body[m.end():m.end() + 400]).strip()
        return "" if after.startswith("Android") else m.group(0)
    body = re.sub(r"<figure>\s*<img[^>]*>\s*</figure>", drop_follow, body)

    def rep_img(m):
        src = re.search(r'src="([^"]+)"', m.group(0)).group(1)
        return f'<p><img src="{foto_upload(src, title)}" alt="" /></p>'
    body = re.sub(r"<figure>\s*<img[^>]*>\s*</figure>", rep_img, body)

    body = body.replace("utm_source=note", "utm_source=hatena").replace("utm_source%3Dnote", "utm_source%3Dhatena")
    eye = d.get("eyecatch")
    if eye:
        body = f'<p><img src="{foto_upload(eye, title)}" alt="{escape(title)}" /></p>' + body
    tags = []
    for h in d.get("hashtag_notes") or []:
        n = ((h.get("hashtag") or {}).get("name") or "").lstrip("#").strip()
        if n and n not in tags:
            tags.append(n)
    if not tags:
        tags = CFG["default_tags"]
    return title, body, tags[:10]


def entry_xml(title, html, tags, when, scheduled):
    cats = "".join(f'<category term="{escape(t, {chr(34): "&quot;"})}" />' for t in tags)
    ctl = ("<app:control><app:draft>yes</app:draft><hatenablog:scheduled>yes</hatenablog:scheduled></app:control>"
           if scheduled else "<app:control><app:draft>no</app:draft></app:control>")
    return ('<?xml version="1.0" encoding="utf-8"?>'
            '<entry xmlns="http://www.w3.org/2005/Atom" xmlns:app="http://www.w3.org/2007/app" '
            'xmlns:hatenablog="http://www.hatena.ne.jp/info/xmlns#hatenablog">'
            f"<title>{escape(title)}</title><author><name>{HID}</name></author>"
            f'<content type="text/html">{escape(html)}</content>'
            f"<updated>{when.isoformat()}</updated>{cats}{ctl}</entry>")


# ---------- 예약 시각 ----------

def next_slot(after):
    hours = CFG["slots"]
    d = after.date()
    while True:
        for h in hours:
            t = dt.datetime(d.year, d.month, d.day, h, 0, tzinfo=JST)
            if t > after:
                return t
        d += dt.timedelta(days=1)


def main():
    if not KEY and not DRY:
        sys.exit("HATENA_API_KEY 비밀값이 없습니다")
    notes = note_list()
    cutoff = dt.datetime.fromisoformat(CFG["cutoff"])
    now = dt.datetime.now(JST)
    pending = [n for n in notes if n["key"] not in DONE and n["key"] not in CFG.get("skip", [])]
    if ONLY:
        pending = [n for n in notes if n["key"] == ONLY]
    print(f"note {len(notes)}편, 남은 것 {len(pending)}편")

    last = max([dt.datetime.fromisoformat(v["at"]) for v in DONE.values() if v.get("queued")] + [now + dt.timedelta(minutes=30)])
    start = dt.datetime.fromisoformat(CFG["queue_start"])
    if last < start:
        last = start - dt.timedelta(minutes=1)

    count = 0
    fail = 0
    for n in pending:
        if count >= LIMIT:
            break
        old = dt.datetime.fromisoformat(n["at"]) < cutoff
        if old:
            when = next_slot(last)
            last = when
        else:
            when = now
        print(f"- {n['key']} {when:%m-%d %H:%M} {'예약' if old else '바로'} {n['name']}")
        count += 1
        if DRY:
            continue
        try:
            d = note_detail(n["key"])
            title, html, tags = convert(d)
            xml = entry_xml(title, html, tags, when, old and when > now)
            st, body, hdr = http(ENTRY_URL, xml.encode("utf-8"),
                                 dict(basic(), **{"Content-Type": "application/xml"}), "POST")
            m = re.search(rb'<link rel="alternate" type="text/html" href="([^"]+)"', body)
            DONE[n["key"]] = {"entry": m.group(1).decode() if m else hdr.get("Location", ""),
                              "at": when.isoformat(), "queued": old, "title": title}
            json.dump(DONE, open(DONE_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            print("   ok", DONE[n["key"]]["entry"])
            time.sleep(2)
        except urllib.error.HTTPError as e:
            fail += 1
            print("   실패", e.code, e.read()[:300])
            if e.code in (401, 403):
                break
        except Exception as e:
            fail += 1
            print("   실패", e)
    print(f"끝: {count}편 처리, 실패 {fail}")
    sys.exit(1 if fail else 0)


if __name__ == "__main__":
    main()
