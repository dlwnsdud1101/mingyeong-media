# 지금 썸네일 받아 오기: yt/thumbget.json [{"id","kind"}] -> yt/thumbget/<id>.jpg
import json, os, urllib.request
os.makedirs('yt/thumbget', exist_ok=True)
for j in json.load(open('yt/thumbget.json')):
    names = (['oardefault', 'maxresdefault'] if j['kind'] == 'short' else ['maxresdefault', 'sddefault'])
    ok = None
    for n in names:
        try:
            with urllib.request.urlopen(f"https://i.ytimg.com/vi/{j['id']}/{n}.jpg", timeout=30) as r: b = r.read()
            if len(b) > 5000: open(f"yt/thumbget/{j['id']}.jpg", 'wb').write(b); ok = n; break
        except Exception as e: pass
    print(j['id'], ok)
os.remove('yt/thumbget.json')
