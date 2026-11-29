# 인스타그램 릴스 하루 한 편 자동 게시 (Instagram API with Instagram Login)
# 사용: python ig/post.py kr   (토큰은 환경변수 IG_TOKEN_KR 등에서 읽음)
import json, os, sys, time, urllib.parse, urllib.request

ACC = sys.argv[1]
RAW = "https://raw.githubusercontent.com/" + os.environ.get("GITHUB_REPOSITORY", "dlwnsdud1101/mingyeong-media") + "/main/"
TOKEN = os.environ.get("IG_TOKEN_" + ACC.upper(), "")
DRY = os.environ.get("DRY_RUN") == "1"
IG_IDS = {"kr": "17841458801180522", "jp": "17841452187040049", "tw": "17841429960065952", "en": "17841455837722812"}
# IGAA… = 인스타 로그인 토큰(graph.instagram.com), EAA… = 페이스북 계열 토큰(graph.facebook.com)
BASE = "https://graph.facebook.com/v23.0" if TOKEN.startswith("EAA") else "https://graph.instagram.com"

def call(method, path, **params):
    params["access_token"] = TOKEN
    data = urllib.parse.urlencode(params)
    if method == "GET":
        req = urllib.request.Request(f"{BASE}/{path}?{data}")
    else:
        req = urllib.request.Request(f"{BASE}/{path}", data=data.encode(), method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise SystemExit(f"API 오류 {e.code}: {e.read().decode()[:500]}")

queue = json.load(open(f"ig/{ACC}/queue.json", encoding="utf-8"))
state_path = f"ig/{ACC}/next.txt"
i = int(open(state_path).read().strip()) if os.path.exists(state_path) else 0
if i >= len(queue):
    print("대기열이 비었습니다."); sys.exit(0)
item = queue[i]
if not TOKEN:
    print("토큰이 아직 없어 건너뜀"); sys.exit(0)
if not DRY:
    # 12/6까지는 Business Suite 예약분이 올라가므로 12/7(한국시간)부터 게시
    import datetime
    kst = datetime.datetime.utcnow() + datetime.timedelta(hours=9)
    if kst.date() < datetime.date(2026, 12, 7) and os.environ.get("FORCE") != "1":
        print("12/7 전이라 건너뜀"); sys.exit(0)
if BASE.startswith("https://graph.facebook.com"):
    me = call("GET", IG_IDS[ACC], fields="username")
    me["user_id"] = IG_IDS[ACC]
else:
    me = call("GET", "me", fields="user_id,username")
print("계정:", me.get("username"), "| 올릴 편:", i, item["video"])
if DRY:
    sys.exit(0)

params = dict(media_type="REELS", video_url=RAW + item["video"], caption=item["caption"], share_to_feed="true")
if item.get("cover"):
    params["cover_url"] = RAW + item["cover"]
c = call("POST", f"{me['user_id']}/media", **params)
cid = c["id"]
for _ in range(60):
    st = call("GET", cid, fields="status_code,status").get("status_code")
    if st == "FINISHED":
        break
    if st in ("ERROR", "EXPIRED"):
        raise SystemExit(f"영상 처리 실패: {st}")
    time.sleep(10)
else:
    raise SystemExit("영상 처리 시간 초과")
p = call("POST", f"{me['user_id']}/media_publish", creation_id=cid)
print("게시 완료:", p.get("id"))
open(state_path, "w").write(str(i + 1))
