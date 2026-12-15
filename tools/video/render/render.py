"""命鏡 대화형 쇼츠 렌더러: 낭독 wav + 캐릭터 3장 세트 -> 세로 mp4 (1080x1920, 30fps)."""
import json, sys, math, random, subprocess, wave, os
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import os as _os
_NOTO = _os.environ.get("MG_NOTO_DIR", "/usr/share/fonts/opentype/noto/")   # 글꼴 폴더(윈도우면 바꿔 지정)
_FD = _os.environ.get("MG_FONT_DIR", "/home/claude/fonts/")

W, H, FPS = 1080, 1920, 30
GAP = 0.25  # 대사 사이 쉼(초)
FONT = (_NOTO + "NotoSansCJK-Bold.ttc")
FONT_IDX = {"ja": 0, "ko": 1, "zh-CN": 2, "zh-TW": 3}
COL = {"ijeong": (40, 52, 110), "seorin": (70, 140, 210)}


def load_wav(p):
    with wave.open(p) as w:
        rate = w.getframerate()
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    return a, rate


def split_full(a, rate, texts):
    """한 번에 만든 대화 낭독을 대사별로 자른다.
    쉼 후보 가운데, 글자 수로 예상한 경계 위치에 가장 잘 맞는 n-1곳을 고른다(순서 유지, DP)."""
    n = len(texts)
    hop = int(rate * 0.02)
    e = np.array([np.sqrt(np.mean(a[i:i + hop] ** 2)) for i in range(0, len(a) - hop, hop)])
    thr = max(0.006, np.percentile(e, 60) * 0.12)
    sil = e < thr
    runs, i = [], 0
    while i < len(sil):
        if sil[i]:
            j = i
            while j < len(sil) and sil[j]: j += 1
            runs.append((i, j)); i = j
        else:
            i += 1
    voiced = np.where(~sil)[0]
    v0, v1 = voiced[0], voiced[-1]
    cand = [(s0, s1) for s0, s1 in runs if s0 > v0 and s1 < v1 and (s1 - s0) >= 6]  # 0.12초 이상 쉼
    w = [len(t.replace(" ", "")) + 3 for t in texts]
    cum = np.cumsum(w)[:-1] / sum(w)
    exp = [v0 + c * (v1 - v0) for c in cum]
    m = len(cand)
    if m < n - 1:
        raise SystemExit(f"쉼이 {m}곳뿐 (필요 {n-1})")
    mid = [(s0 + s1) / 2 for s0, s1 in cand]
    ln = [s1 - s0 for s0, s1 in cand]
    INF = 1e18
    # dp[k][j]: k번째 경계를 후보 j에 둘 때 최소 비용
    cost = lambda k, j: abs(mid[j] - exp[k]) - 8.0 * min(ln[j], 40)
    dp = [[INF] * m for _ in range(n - 1)]; bk = [[-1] * m for _ in range(n - 1)]
    for j in range(m): dp[0][j] = cost(0, j)
    for k in range(1, n - 1):
        best, bj = INF, -1
        for j in range(m):
            if j > 0 and dp[k - 1][j - 1] < best: best, bj = dp[k - 1][j - 1], j - 1
            if bj >= 0: dp[k][j] = best + cost(k, j); bk[k][j] = bj
    j = min(range(m), key=lambda x: dp[n - 2][x]); picks = [j]
    for k in range(n - 2, 0, -1):
        j = bk[k][j]; picks.append(j)
    picks = picks[::-1]
    segs, start = [], v0
    for p in picks:
        s0, s1 = cand[p]
        segs.append(a[max(0, start - 3) * hop:(s0 + 2) * hop]); start = s1
    segs.append(a[max(0, start - 3) * hop:(v1 + 10) * hop])
    return segs


PANEL = (60, 345, 1020, 885)  # x0, y0, x1, y1 (960x600)


def chart_card(kind, font_path):
    """명식 카드(글자 없는 언어 공통): 時日月年 × 天干/地支, 강조 글자 하나."""
    w, h = PANEL[2] - PANEL[0], PANEL[3] - PANEL[1]
    im = Image.new("RGB", (w, h), (252, 250, 246))
    d = ImageDraw.Draw(im)
    fH = ImageFont.truetype(font_path, 40, index=3)
    fC = ImageFont.truetype(font_path, 88, index=3)
    fT = ImageFont.truetype(font_path, 44, index=3)
    cols = ["時", "日", "月", "年"]
    CH = {"taohua": (["己", "庚", "丙", "甲"], ["卯", "午", "寅", "子"]),
          "shokushou": (["己", "庚", "丙", "甲"], ["卯", "午", "寅", "子"]),
          "yima": (["庚", "戊", "壬", "丁"], ["申", "午", "寅", "亥"]),
          "gwanseong": (["辛", "甲", "辛", "乙"], ["未", "申", "巳", "酉"]),
          "jaeseong": (["壬", "甲", "癸", "乙"], ["申", "子", "亥", "卯"])}
    stems, branches = CH[kind]
    G, R, Y, W_, B = (60, 140, 80), (200, 60, 50), (170, 120, 50), (150, 150, 150), (40, 80, 160)
    EL = {"甲": G, "乙": G, "寅": G, "卯": G, "丙": R, "丁": R, "巳": R, "午": R,
          "戊": Y, "己": Y, "辰": Y, "戌": Y, "丑": Y, "未": Y, "庚": W_, "辛": W_, "申": W_, "酉": W_,
          "壬": B, "癸": B, "亥": B, "子": B}
    hi = {"taohua": (0, (232, 110, 150), "桃花"), "shokushou": (3, (70, 130, 210), "食傷"),
          "yima": (0, (226, 150, 60), "驛馬"),
          "gwanseong": (None, (150, 110, 190), "官星"),
          "jaeseong": (None, (150, 150, 158), "無財星")}[kind]
    multi = {"gwanseong": [(0, 0), (0, 2), (1, 1), (1, 3)]}.get(kind)
    me = {"gwanseong": 1, "jaeseong": 1}.get(kind)
    cw = 180; x0 = (w - cw * 4) // 2; y0 = 40
    for i, c in enumerate(cols):
        cx = x0 + i * cw + cw // 2
        d.text((cx - d.textlength(c, font=fH) / 2, y0), c, font=fH, fill=(120, 120, 120))
        for r, ch in enumerate((stems[i], branches[i])):
            cy = y0 + 64 + r * 160
            box = [cx - 70, cy, cx + 70, cy + 142]
            on = (r, i) in multi if multi else (r == 1 and i == hi[0])
            if on:
                d.rounded_rectangle([box[0] - 8, box[1] - 8, box[2] + 8, box[3] + 8], radius=30, fill=hi[1])
                d.rounded_rectangle(box, radius=24, fill=(255, 255, 255))
            else:
                d.rounded_rectangle(box, radius=24, fill=(255, 255, 255), outline=(225, 222, 215), width=3)
            d.text((cx - d.textlength(ch, font=fC) / 2, cy + 18), ch, font=fC, fill=EL[ch])
            if me is not None and r == 0 and i == me:
                d.rounded_rectangle(box, radius=24, outline=(60, 60, 70), width=5)
    lx = (x0 + hi[0] * cw + cw // 2) if hi[0] is not None else w // 2
    ly = y0 + 64 + 160 + 160
    tw = d.textlength(hi[2], font=fT)
    d.rounded_rectangle([lx - tw / 2 - 24, ly, lx + tw / 2 + 24, ly + 66], radius=33, fill=hi[1])
    d.text((lx - tw / 2, ly + 6), hi[2], font=fT, fill="white")
    return im


def load_panel(spec, img_dir, font_path):
    w, h = PANEL[2] - PANEL[0], PANEL[3] - PANEL[1]
    if spec == "end":
        im = Image.new("RGB", (w, h), (252, 250, 246)); d = ImageDraw.Draw(im)
        fL = ImageFont.truetype(font_path, 150, index=3); fU = ImageFont.truetype(font_path, 50, index=0)
        t = "命鏡"; d.text(((w - d.textlength(t, font=fL)) / 2, 130), t, font=fL, fill=(30, 40, 90))
        u = "myeonggyeong.com"; d.text(((w - d.textlength(u, font=fU)) / 2, 340), u, font=fU, fill=(200, 30, 40))
        return im
    if spec and spec.startswith("chart:"):
        return chart_card(spec[6:], font_path)
    p = os.path.join(img_dir, spec + ".png") if spec and img_dir else None
    if p and os.path.exists(p):
        im = Image.open(p).convert("RGB")
        r = max(w / im.width, h / im.height)
        im = im.resize((int(im.width * r) + 1, int(im.height * r) + 1), Image.LANCZOS)
        return im.crop(((im.width - w) // 2, (im.height - h) // 2, (im.width - w) // 2 + w, (im.height - h) // 2 + h))
    im = Image.new("RGB", (w, h), (236, 236, 240)); d = ImageDraw.Draw(im)
    f = ImageFont.truetype(font_path, 60, index=1); t = f"그림 {spec}"
    d.text(((w - d.textlength(t, font=f)) / 2, h / 2 - 40), t, font=f, fill=(150, 150, 160))
    return im


def wrap(draw, text, font, maxw):
    import re
    NOSTART = "」』）)。、，．.！？!?…ー〜ゃゅょっャュョッぁぃぅぇぉ"
    units = re.findall(r"「[^」]{1,8}」|'[^']{1,10}'|[가-힣A-Za-z0-9À-ɏḀ-ỿ'’]+[^\s가-힣A-Za-z0-9À-ɏḀ-ỿ]?\s?|.", text)

    def run(target):
        lines, cur = [], ""
        for u in units:
            if draw.textlength(cur + u, font=font) > target and cur.strip() and u[0] not in NOSTART:
                lines.append(cur.rstrip()); cur = u.lstrip()
            else:
                cur += u
        if cur.strip(): lines.append(cur.strip())
        return lines

    total = draw.textlength(text, font=font)
    n = max(1, math.ceil(total / maxw))
    for nn in (n, n + 1):
        t = total / nn + 20
        while t <= maxw:
            ls = run(t)
            if len(ls) <= nn and len(ls[-1]) >= 4:
                return ls
            t += 15
    return run(maxw)


def main(script, lang, voice_dir, sprite_dir, out, img_dir=None):
    sc = json.load(open(script, encoding="utf-8"))
    rate = 24000
    clips = []
    full = os.path.join(voice_dir, "full.wav")
    if os.path.exists(full):
        a, rate = load_wav(full)
        for ln, x in zip(sc["lines"], split_full(a, rate, [l[lang] for l in sc["lines"]])):
            clips.append((ln, x))
        for (ln, x) in clips: print(ln["who"], round(len(x) / rate, 2))
    else:
        for i, ln in enumerate(sc["lines"]):
            a, rate = load_wav(os.path.join(voice_dir, f"{i+1:02d}.wav"))
            k = np.where(np.abs(a) > 0.01)[0]
            if len(k): a = a[max(0, k[0] - int(rate * 0.03)):k[-1] + int(rate * 0.12)]
            # 음량 맞추기: 말하는 구간 RMS를 같은 값으로, 피크는 0.95 이하
            fr = int(rate * 0.02)
            env = np.array([np.sqrt((a[j:j + fr] ** 2).mean()) for j in range(0, len(a) - fr, fr)])
            act = env[env > 0.02]
            if len(act):
                g = 0.11 / np.sqrt((act ** 2).mean())
                g = min(g, 0.95 / max(np.abs(a).max(), 1e-6))
                a = (a * g).astype(np.float32)
            clips.append((ln, a))
    # 타임라인
    t, seg, audio = 0.6, [], [np.zeros(int(0.6 * rate), np.float32)]
    for ln, a in clips:
        d = len(a) / rate
        seg.append((t, t + d, ln, a)); audio += [a, np.zeros(int(GAP * rate), np.float32)]
        t += d + GAP
    total = t + 1.2
    audio.append(np.zeros(int(1.2 * rate), np.float32))
    allaudio = np.concatenate(audio)
    wav_out = out + ".wav"
    with wave.open(wav_out, "w") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
        w.writeframes((np.clip(allaudio, -1, 1) * 32767).astype(np.int16).tobytes())

    # 그림
    def spr(name, hgt=610):
        ims = [Image.open(os.path.join(sprite_dir, f)).convert("RGBA")
               for f in sorted(os.listdir(sprite_dir)) if f.startswith(name)]
        bb = [im.getchannel("A").point(lambda v: 255 if v > 10 else 0).getbbox() for im in ims]
        box = (min(b[0] for b in bb), min(b[1] for b in bb), max(b[2] for b in bb), max(b[3] for b in bb))
        out = []
        for im in ims:
            c = im.crop(box); sc_ = hgt / c.height
            out.append(c.resize((int(c.width * sc_), hgt), Image.LANCZOS))
        return out
    S = {"ijeong": spr("ijeong"), "seorin": spr("seorin")}  # [neutral, talking, blink]
    BOT = 1845
    pos = {"ijeong": (30, BOT - S["ijeong"][0].height), "seorin": (W - 30 - S["seorin"][0].width, BOT - S["seorin"][0].height)}
    fi = FONT_IDX.get(lang, 0)
    f_title = ImageFont.truetype(FONT, 80, index=fi)
    f_sub = ImageFont.truetype(FONT, 56, index=fi)
    f_name = ImageFont.truetype(FONT, 40, index=fi)
    f_foot = ImageFont.truetype(FONT, 34, index=fi)

    # 고정 배경
    bg = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(bg)
    ty = 80
    for tl in sc["title"][lang].split("\n"):
        tw = d.textlength(tl, font=f_title); d.text(((W - tw) / 2, ty), tl, font=f_title, fill="black"); ty += 102
    d.rectangle([(W - 520) / 2, ty + 14, (W + 520) / 2, ty + 21], fill=(200, 30, 40))
    foot = "命鏡  myeonggyeong.com"
    d.text(((W - d.textlength(foot, font=f_foot)) / 2, H - 62), foot, font=f_foot, fill=(110, 110, 110))

    # 입 움직임: 프레임별 소리 크기
    def level(a, i0):
        n = rate // FPS
        s = a[i0:i0 + n]
        return float(np.sqrt(np.mean(s ** 2))) if len(s) else 0.0

    panels = [load_panel(ln.get("img"), img_dir, FONT) for ln, _ in clips]
    pw, ph = PANEL[2] - PANEL[0], PANEL[3] - PANEL[1]
    mask = Image.new("L", (pw, ph), 0); ImageDraw.Draw(mask).rounded_rectangle([0, 0, pw - 1, ph - 1], radius=36, fill=255)

    def zoomed(im, z):
        # 소수점 단위로 잘라 확대해서 프레임마다 흔들리지 않게
        cw, ch = pw / z, ph / z
        x0, y0 = (pw - cw) / 2, (ph - ch) / 2
        return im.resize((pw, ph), Image.BICUBIC, box=(x0, y0, x0 + cw, y0 + ch))

    def panel_at(tm):
        idx = 0
        for k, sg in enumerate(seg):
            if tm >= sg[0] - 0.05: idx = k
        def zf(k, t):
            st = seg[k][0]; en = seg[k + 1][0] if k + 1 < len(seg) else total
            return 1.0 + 0.03 * min(1, max(0, (t - st) / max(0.5, en - st)))
        cur_im = zoomed(panels[idx], zf(idx, tm))
        fade = 0.4
        if idx > 0 and tm - seg[idx][0] < fade and ln_img(idx) != ln_img(idx - 1):
            a = max(0, (tm - seg[idx][0]) / fade)
            prev = zoomed(panels[idx - 1], zf(idx - 1, seg[idx][0]))
            return Image.blend(prev, cur_im, a)
        return cur_im

    def ln_img(k): return clips[k][0].get("img")

    random.seed(7)
    blinks = {k: set() for k in S}
    for k in S:
        tt = random.uniform(1, 3)
        while tt < total:
            for j in range(4): blinks[k].add(int(tt * FPS) + j)
            tt += random.uniform(2.5, 4.5)

    nfr = int(total * FPS)
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", wav_out,
                           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                           "-c:a", "aac", "-b:a", "160k", "-shortest", out], stdin=subprocess.PIPE)
    for f in range(nfr):
        tm = f / FPS
        cur = next((s for s in seg if s[0] - 0.05 <= tm <= s[1] + GAP), None)
        im = bg.copy(); dr = ImageDraw.Draw(im)
        im.paste(panel_at(tm), (PANEL[0], PANEL[1]), mask)
        who = cur[2]["who"] if cur else None
        for k in ("ijeong", "seorin"):
            idx = 0
            dy = 0
            if who == k and cur[0] <= tm <= cur[1]:
                lv = level(cur[3], int((tm - cur[0]) * rate))
                if lv > 0.02 and (f // 3) % 2 == 0: idx = 1
                dy = int(-8 * abs(math.sin(tm * 6)))
            if f in blinks[k] and idx == 0: idx = 2
            x, y = pos[k]
            im.paste(S[k][idx], (x, y + dy), S[k][idx])
        if cur:
            ln = cur[2]; k = ln["who"]
            lines = wrap(dr, ln[lang], f_sub, 900)
            bh = 66 * len(lines) + 110
            top = 1050 - bh // 2
            dr.rounded_rectangle([60, top, W - 60, top + bh], radius=36, fill=(247, 247, 250), outline=COL[k], width=6)
            nm = sc["speakers"][k]["name"][lang]
            nw = dr.textlength(nm, font=f_name)
            nx = 100 if k == "ijeong" else W - 100 - nw - 40
            dr.rounded_rectangle([nx, top - 32, nx + nw + 40, top + 32], radius=20, fill=COL[k])
            dr.text((nx + 20, top - 26), nm, font=f_name, fill="white")
            yy = top + 55
            for l in lines:
                dr.text(((W - dr.textlength(l, font=f_sub)) / 2, yy), l, font=f_sub, fill="black"); yy += 66
        ff.stdin.write(im.tobytes())
    ff.stdin.close(); ff.wait()
    os.remove(wav_out)
    print("done", out, round(total, 1), "s")


if __name__ == "__main__":
    main(*sys.argv[1:7])
