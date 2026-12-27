# 유튜브가 영상 처리를 끝낼 때까지 기다린다. 처리 전에 썸네일을 보내면 쇼츠의 세로 썸네일이 적용되지 않을 수 있다(2026-12-25 삼재 쇼츠).
import json, time, urllib.request
def wait_ready(vid, token, limit=1200, step=20):
    t = time.time(); s = "?"
    while True:
        try:
            r = urllib.request.Request(f"https://www.googleapis.com/youtube/v3/videos?part=processingDetails&id={vid}", headers={"Authorization": "Bearer " + token})
            with urllib.request.urlopen(r, timeout=60) as x: s = json.load(x)["items"][0]["processingDetails"]["processingStatus"]
        except Exception as e: s = "확인 못 함 " + str(e)[:80]
        if s in ("succeeded", "failed", "terminated") or time.time() - t > limit: break
        time.sleep(step)
    print("  영상 처리:", vid, s, f"{time.time() - t:.0f}초"); return s == "succeeded"
