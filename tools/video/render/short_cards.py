"""쇼츠용 글자 카드 (960x600, 세로 화면에서 읽히는 큰 글자). 긴 영상 카드와 내용은 같고 크기만 다르다."""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from PIL import Image, ImageDraw, ImageFont
import long_text as LT
import os as _os
_NOTO = _os.environ.get("MG_NOTO_DIR", "/usr/share/fonts/opentype/noto/")   # 글꼴 폴더(윈도우면 바꿔 지정)
_FD = _os.environ.get("MG_FONT_DIR", "/home/claude/fonts/")
W, H = 960, 600
SANS = (_NOTO + "NotoSansCJK-Bold.ttc")
SERIF = (_NOTO + "NotoSerifCJK-Bold.ttc")
RED, INK, GREY, CREAM = (200, 30, 40), (24, 24, 30), (120, 120, 128), (252, 250, 246)
BREAK = "。、，．,. 는은이가을를에도와과로고며서면만의"

def base():
    im = Image.new("RGB", (W, H), CREAM); return im, ImageDraw.Draw(im)
def font(path, size, lang):
    if lang == "th": return ImageFont.truetype((_FD + "Prompt-700.ttf") if "Black" in path else (_FD + "Prompt-600.ttf"), size)
    return ImageFont.truetype(path, size, index=LT.IDX[lang])
def wrap(d, text, f, maxw, lang):
    if d.textlength(text, font=f) <= maxw: return [text]
    units = text.split(" ") if lang in ("ko","en","es","vi") else list(text)
    sep = " " if lang in ("ko","en","es","vi") else ""
    if lang == "th":
        from thtok import tok
        units = tok(text); sep = ""
    lines, cur = [], ""
    for u in units:
        t = (cur + sep + u) if cur else u
        if d.textlength(t, font=f) <= maxw: cur = t
        else:
            if lang != "ko" and u in "。、，？！」』》" and cur: cur += u; continue
            lines.append(cur); cur = u
    if cur: lines.append(cur)
    # 줄 길이를 고르게: 줄 수는 그대로 두고 폭만 줄여 다시 나눈다
    n = len(lines)
    for mw in range(int(maxw * 0.55), int(maxw), 20):
        ls, cur = [], ""
        for u in units:
            t = (cur + sep + u) if cur else u
            if d.textlength(t, font=f) <= mw: cur = t
            else:
                if lang != "ko" and u in "。、，？！」』》" and cur: cur += u; continue
                ls.append(cur); cur = u
        if cur: ls.append(cur)
        if len(ls) == n: return ls
    return lines
def ctext(d, y, t, f, fill=INK): d.text(((W - d.textlength(t, font=f)) / 2, y), t, font=f, fill=fill)
def block(d, y, lines, f, gap, fill=INK):
    for l in lines: ctext(d, y, l, f, fill); y += f.size + gap
    return y

def quote(key, lang, orig_lines=None, osize=130):
    im, d = base(); tr, srcname = LT.QTR[lang][key]
    ol = orig_lines or [LT.ORIG[key]]
    fo = ImageFont.truetype(SERIF, osize, index=LT.IDX["zh-TW"])
    while max(d.textlength(l, font=fo) for l in ol) > W - 90: osize -= 4; fo = ImageFont.truetype(SERIF, osize, index=LT.IDX["zh-TW"])
    ft = font(SANS, 46, lang); fs = font(SANS, 32, lang)
    tl = wrap(d, tr, ft, W - 110, lang)
    hh = len(ol) * (osize + 18) + int(osize * 0.32) + 40 + len(tl) * (46 + 14) + 30 + 32
    y = (H - hh) // 2
    y = block(d, y, ol, fo, 18) + int(osize * 0.32)
    d.line((W / 2 - 50, y, W / 2 + 50, y), fill=RED, width=6); y += 38
    y = block(d, y, tl, ft, 14) + 16
    ctext(d, y, srcname, fs, GREY)
    return im

def pairs(lang):
    im, d = base(); head, rows = LT.TX[lang]["yin"]
    fh = font(SANS, 50, lang); f = font(SANS, 54, lang)
    while max(d.textlength(a + "  →  " + b, font=f) for a, b in rows) > W - 80: f = font(SANS, f.size - 2, lang)
    y = 80; ctext(d, y, head, fh); y += 50 + 44
    d.line((W / 2 - 50, y, W / 2 + 50, y), fill=RED, width=6); y += 70
    for a, b in rows:
        w = d.textlength(a + "  →  " + b, font=f); x = (W - w) / 2
        for part, col in ((a, GREY), ("  →  ", RED), (b, INK)):
            d.text((x, y), part, font=f, fill=col); x += d.textlength(part, font=f)
        y += f.size + 70
    return im

def bullets(head, items, lang):
    im, d = base(); fh = font(SANS, 52, lang); f = font(SANS, 42, lang)
    wrapped = [wrap(d, t, f, W - 190, lang) for t in items]
    hh = 52 + 22 + 50 + sum(len(w) * 54 + 26 for w in wrapped)
    y = (H - hh) // 2 - 10; ctext(d, y, head, fh); y += 52 + 44
    d.line((W / 2 - 50, y, W / 2 + 50, y), fill=RED, width=6); y += 50
    for w in wrapped:
        d.ellipse((70, y + 16, 88, y + 34), fill=RED)
        for l in w: d.text((110, y), l, font=f, fill=INK); y += 54
        y += 26
    return im

def pairs_of(head, rows, lang, size=72):
    im, d = base(); fh = font(SANS, 46, lang); f = font(SANS, size, lang)
    while d.textlength(head, font=fh) > W - 80: fh = font(SANS, fh.size - 2, lang)
    while max(d.textlength(a + "  →  " + b, font=f) for a, b in rows) > W - 70: f = font(SANS, f.size - 2, lang)
    n = len(rows); gap = 40 if n <= 2 else 30
    hh = fh.size + 36 + 50 + n * f.size + (n - 1) * gap; y = (H - hh) // 2 - 6
    ctext(d, y, head, fh); y += fh.size + 36
    d.line((W / 2 - 50, y, W / 2 + 50, y), fill=RED, width=6); y += 50
    for a, b in rows:
        w = d.textlength(a + "  →  " + b, font=f); x = (W - w) / 2
        for part, col in ((a, GREY), ("  →  ", RED), (b, INK)):
            g = ImageFont.truetype(SANS, f.size, index=0) if lang == "th" and "→" in part else f
            d.text((x, y), part, font=g, fill=col); x += d.textlength(part, font=g)
        y += f.size + gap
    return im

def big(title, sub, lang):
    im, d = base(); ft = font(SANS, 120, lang); fs = font(SANS, 46, lang)
    while d.textlength(title, font=ft) > W - 100: ft = font(SANS, ft.size - 4, lang)
    sl = wrap(d, sub, fs, W - 140, lang); hh = ft.size + 70 + len(sl) * 62; y = (H - hh) // 2 - 10
    ctext(d, y, title, ft, RED); y += ft.size + 70
    block(d, y, sl, fs, 16, (60, 60, 68)); return im

def hidden(lang):
    head, has, hid, foot = LT.TX[lang]["hc"]; im, d = base()
    fh = font(SANS, 44, lang)
    while d.textlength(head, font=fh) > W - 70: fh = font(SANS, fh.size - 2, lang)
    ctext(d, 34, head, fh); d.line((W / 2 - 50, 104, W / 2 + 50, 104), fill=RED, width=6)
    fc = ImageFont.truetype(SERIF, 150, index=LT.IDX["zh-TW"]); fl = font(SANS, 38, lang); PINK = (232, 110, 150)
    for i, c in enumerate("申酉戌"):
        cx = W // 2 + (i - 1) * 285; x0, y0, x1, y1 = cx - 120, 135, cx + 120, 405
        cw = d.textlength(c, font=fc)
        if i == 1:
            d.rounded_rectangle((x0, y0, x1, y1), radius=30, fill=(255, 244, 247))
            for x in range(x0 + 20, x1 - 20, 26): d.line((x, y0, x + 13, y0), fill=PINK, width=6); d.line((x, y1, x + 13, y1), fill=PINK, width=6)
            for y in range(y0 + 20, y1 - 20, 26): d.line((x0, y, x0, y + 13), fill=PINK, width=6); d.line((x1, y, x1, y + 13), fill=PINK, width=6)
            d.text((cx - cw / 2, 160), c, font=fc, fill=(236, 150, 176)); col = RED; lab = hid
        else:
            d.rounded_rectangle((x0, y0, x1, y1), radius=30, fill="white", outline=(60, 70, 110), width=6)
            d.text((cx - cw / 2, 160), c, font=fc, fill=INK); col = GREY; lab = has
        d.text((cx - d.textlength(lab, font=fl) / 2, 420), lab, font=fl, fill=col)
    ff = font(SANS, 42, lang)
    while d.textlength(foot, font=ff) > W - 70: ff = font(SANS, ff.size - 2, lang)
    ctext(d, 505, foot, ff, (60, 60, 68)); return im

CTA = {"ko": ("사주 매력 분석", ["구글 플레이에서 '命鏡' 검색", "아이폰 · PC는 myeonggyeong.com"]),
       "ja": ("魅力分析", ["Google Play で「命鏡」を検索", "iPhone・パソコンは myeonggyeong.com"]),
       "zh-TW": ("魅力分析", ["在 Google Play 搜尋「命鏡」", "iPhone・電腦請到 myeonggyeong.com"])}

def cta(lang):
    title, rows = CTA[lang]; im, d = base()
    fl = ImageFont.truetype(SERIF, 120, index=LT.IDX["zh-TW"]); ft = font(SANS, 64, lang); f = font(SANS, 40, lang)
    y = 50; ctext(d, y, "命鏡", fl, (30, 40, 90)); y += 120 + 46
    ctext(d, y, title, ft, RED); y += 64 + 34
    d.line((W / 2 - 50, y, W / 2 + 50, y), fill=RED, width=6); y += 44
    for r in rows:
        g = f
        while d.textlength(r, font=g) > W - 80: g = font(SANS, g.size - 2, lang)
        ctext(d, y, r, g, INK); y += 66
    return im

def bullets_fit(head, items, lang):
    for size in (42, 40, 38, 36, 34, 32):
        im, d = base(); fh = font(SANS, 48, lang); f = font(SANS, size, lang)
        wrapped = [wrap(d, t, f, W - 180, lang) for t in items]; lh = size + 12
        hh = 48 + 40 + 44 + sum(len(w) * lh + 20 for w in wrapped)
        if hh <= H - 50: break
    y = (H - hh) // 2; ctext(d, y, head, fh); y += 48 + 40
    d.line((W / 2 - 50, y, W / 2 + 50, y), fill=RED, width=6); y += 44
    for w in wrapped:
        d.ellipse((66, y + size // 2 - 6, 84, y + size // 2 + 12), fill=RED)
        for l in w: d.text((106, y), l, font=f, fill=INK); y += lh
        y += 20
    return im

def hook(l1, l2, key, lang):
    """첫 3초용 큰 질문 카드. key에 해당하는 글자는 빨강."""
    im, d = base()
    def fitf(t, size):
        f = font((_NOTO + "NotoSansCJK-Black.ttc"), size, lang)
        while d.textlength(t, font=f) > W - 70: f = font((_NOTO + "NotoSansCJK-Black.ttc"), f.size - 4, lang)
        return f
    f1, f2 = fitf(l1, 124), fitf(l2, 124)
    hh = f1.size + 44 + f2.size; y = (H - hh) // 2 - 14
    for t, f in ((l1, f1), (l2, f2)):
        x = (W - d.textlength(t, font=f)) / 2; i = t.find(key) if key else -1
        parts = [(t, INK)] if i < 0 else [(t[:i], INK), (key, RED), (t[i + len(key):], INK)]
        for s, c in parts:
            d.text((x, y), s, font=f, fill=c); x += d.textlength(s, font=f)
        y += f.size + 44
    return im

def bullets_upto(head, items, lang, k):
    for size in (42, 40, 38, 36, 34, 32):
        im, d = base(); fh = font(SANS, 48, lang); f = font(SANS, size, lang)
        wrapped = [wrap(d, t, f, W - 180, lang) for t in items]; lh = size + 12
        hh = 48 + 40 + 44 + sum(len(w) * lh + 20 for w in wrapped)
        if hh <= H - 50: break
    y = (H - hh) // 2; ctext(d, y, head, fh); y += 48 + 40
    d.line((W / 2 - 50, y, W / 2 + 50, y), fill=RED, width=6); y += 44
    for n, w in enumerate(wrapped):
        new = n == k - 1
        if n < k:
            d.ellipse((66, y + size // 2 - 6, 84, y + size // 2 + 12), fill=RED)
            for j, l in enumerate(w): d.text((106, y + j * lh), l, font=f, fill=INK if new else (150, 150, 158))
        y += len(w) * lh + 20
    return im

def pairs_upto(head, rows, lang, k, size=60):
    im, d = base(); fh = font(SANS, 48, lang); f = font(SANS, size, lang)
    while d.textlength(head, font=fh) > W - 80: fh = font(SANS, fh.size - 2, lang)
    while max(d.textlength(a + "  →  " + b, font=f) for a, b in rows) > W - 70: f = font(SANS, f.size - 2, lang)
    n = len(rows); gap = 40 if n <= 2 else 30
    hh = fh.size + 36 + 50 + n * f.size + (n - 1) * gap; y = (H - hh) // 2 - 6
    ctext(d, y, head, fh); y += fh.size + 36
    d.line((W / 2 - 50, y, W / 2 + 50, y), fill=RED, width=6); y += 50
    for i, (a, b) in enumerate(rows):
        if i < k:
            w = d.textlength(a + "  →  " + b, font=f); x = (W - w) / 2
            for part, col in ((a, GREY), ("  →  ", RED), (b, INK)):
                d.text((x, y), part, font=f, fill=col); x += d.textlength(part, font=f)
        y += f.size + gap
    return im
