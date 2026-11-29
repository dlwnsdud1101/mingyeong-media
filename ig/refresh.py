# 장기 토큰(60일) 갱신: 새 토큰을 표준출력으로 내보냄
import json, os, sys, urllib.request
t = os.environ["IG_TOKEN_" + sys.argv[1].upper()]
with urllib.request.urlopen("https://graph.instagram.com/refresh_access_token?grant_type=ig_refresh_token&access_token=" + t, timeout=60) as r:
    print(json.load(r)["access_token"])
