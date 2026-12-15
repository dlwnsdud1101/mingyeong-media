"""命鏡 긴 영상 렌더러 (가로 1920x1080, 30fps): 낭독 wav + 캐릭터 + 그림/자동 카드 -> mp4.
usage: python3 -I render_long.py <script.json> <voice_dir> <sprite_dir> <out.mp4> <img_dir1,img_dir2,...> [gap]"""
import json, sys, math, random, subprocess, wave, os, re
from multiprocessing import Pool
import numpy as np
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render as R
import long_text as LT
import os as _os
_NOTO = _os.environ.get("MG_NOTO_DIR", "/usr/share/fonts/opentype/noto/")   # 글꼴 폴더(윈도우면 바꿔 지정)
_FD = _os.environ.get("MG_FONT_DIR", "/home/claude/fonts/")
LG = 'ko'

W, H, FPS = 1920, 1080, 30
SANS = (_NOTO + "NotoSansCJK-Bold.ttc")
SANSR = (_NOTO + "NotoSansCJK-Regular.ttc")
SERIF = (_NOTO + "NotoSerifCJK-Bold.ttc")
KR = 1
RED, INK, GREY = (200, 30, 40), (24, 24, 30), (120, 120, 128)
CREAM = (252, 250, 246)
COL = {"ijeong": (40, 52, 110), "seorin": (70, 140, 210)}
NAME = {"ijeong": "이정 선생", "seorin": "서린"}
PX, PY, PW, PH = 420, 64, 1080, 608
SUBX0, SUBX1, SUBTOP = 420, 1500, 730
BX, BY, BW, BH = 440, 30, 1440, 810          # 크게 보기(서린이 빠졌을 때) 그림 칸
SOLO_MIN, SOLO_GAP, TR = 6.0, 20.0, 0.45
ANIM = os.environ.get("ANIM", "1") != "0"   # 카드 줄이 차례로 나타나기, 원문 써지기
PUNCH = float(os.environ.get("PUNCH", 7.0))   # 그림이 이보다 오래 나오면 넓게/당겨 보기를 번갈아      # 크게 보기: 최소 길이, 다음까지 간격, 전환 시간


def F(path, size): return ImageFont.truetype(path, size, index=LT.IDX[LG])


def center(d, y, text, font, fill=INK, cx=PW // 2):
    d.text((cx - d.textlength(text, font=font) / 2, y), text, font=font, fill=fill)


def fit(d, text, path, size, maxw, minsize=28):
    while size > minsize and d.textlength(text, font=F(path, size)) > maxw: size -= 2
    return F(path, size)


def card_base():
    im = Image.new("RGB", (PW, PH), CREAM); return im, ImageDraw.Draw(im)


QUOTES = {
 "日出": ("日出於暘谷，浴於咸池。", "해는 양곡에서 떠올라 함지에서 몸을 씻는다.", "『회남자(淮南子)』 천문훈"),
 "桃花主淫": ("桃花主淫", "도화는 음란함을 주관한다.", "『연해자평(淵海子平)』"),
 "師巫": ("師巫藥術牙儈等輩 … 皆亡神咸池二位主領", "무당, 약 파는 사람, 거간꾼 같은 이들은 … 모두 망신과 함지(도화)가 주관한다.", "『삼명통회(三命通會)』에 실린 『옥정오결』 풀이"),
 "有官星": ("有官星犯之得其正", "관성이 함께 있으면 도화는 바르게 쓰인다.", "『연해자평(淵海子平)』"),
 "咸池驛馬": ("咸池驛馬縱有驗、總之於理不長。", "함지(도화)와 역마는 설령 맞는 때가 있더라도, 이치로 보면 오래가지 못한다.", "『적천수(滴天髓)』 여명장 원주"),
 "侵淫": ("淫，侵淫隨理也。一曰久雨為淫。", "음(淫)은 물이 결을 따라 스며들어 번지는 것이다. 오래 내리는 비를 음이라고도 한다.", "『설문해자(說文解字)』"),
 "後人": ("後人之謬言", "뒷사람이 지어낸 잘못된 말", "임철초(任鐵樵), 『적천수』 주"),
}


def quote_card(key):
    o = LT.ORIG[key]; t, s = LT.QTR[LG][key]; im, d = card_base()
    fo = fit(d, o, SERIF, 64, PW - 120, 34)
    d.text((70, 60), "“", font=F(SERIF, 120), fill=(232, 205, 205))
    center(d, 200 - fo.size // 2, o, fo)
    d.line((PW // 2 - 50, 280, PW // 2 + 50, 280), fill=RED, width=5)
    ft = F(SANS, 42); ls = wrap2(d, t, ft, PW - 160); y = 318
    for l in ls: center(d, y, l, ft, (60, 60, 68)); y += 60
    center(d, PH - 84, s, F(SANSR, 32), GREY)
    return im


def list_card(head, items, big=False, show=None):
    im, d = card_base(); fh = F(SANS, 46)
    center(d, 56, head, fh); d.line((PW // 2 - 50, 128, PW // 2 + 50, 128), fill=RED, width=5)
    fs = F(SANS, 42 if big else 38); n = len(items)
    step = min(86, (PH - 190) // max(n, 1)); y = 165 + ((PH - 190) - step * n) // 2
    mw = max(d.textlength(it, font=fit(d, it, SANS, fs.size, PW - 260)) for it in items) if items else 0
    x0 = max(60, int((PW - (34 + mw)) / 2))   # 글 묶음을 화면 가운데로
    for i_, it in enumerate(items):
        if show is not None and i_ >= show: break
        x = x0; d.ellipse((x, y + 16, x + 14, y + 30), fill=RED)
        d.text((x + 34, y), it, font=fit(d, it, SANS, fs.size, PW - 260), fill=INK); y += step
    return im


def pair_card(head, rows, show=None):
    im, d = card_base(); center(d, 56, head, F(SANS, 46))
    d.line((PW // 2 - 50, 128, PW // 2 + 50, 128), fill=RED, width=5)
    n = len(rows); step = min(120, (PH - 200) // n); y = 175 + ((PH - 200) - step * n) // 2
    fa, fb = F(SANS, 44), F(SANS, 36)
    labs = [r[0] for r in rows if not r[2]]
    sz = 44
    while labs and sz > 28 and 120 + max(d.textlength(a, font=F(SANS, sz)) for a in labs) + 40 > PW * 0.5: sz -= 2
    fl = F(SANS, sz); x2 = max(300, int(120 + (max(d.textlength(a, font=fl) for a in labs) if labs else 0) + 40))
    bws = [d.textlength(b, font=fit(d, b, SANS, 36, PW - 100 - x2)) for (a, b, ar) in rows if not ar]
    off = max(0, int((PW - (x2 - 120 + (max(bws) if bws else 0))) / 2) - 120)   # 표 묶음을 화면 가운데로
    for i_, (a, b, arrow) in enumerate(rows):
        if show is not None and i_ >= show: break
        if arrow:
            aw = d.textlength(a, font=fa); bw = d.textlength(b, font=fa); tot = aw + 140 + bw; x = (PW - tot) / 2
            d.text((x, y), a, font=fa, fill=GREY); d.text((x + aw + 45, y), "→", font=fa, fill=RED)
            d.text((x + aw + 140, y), b, font=fa, fill=INK)
        else:
            d.text((120 + off, y + (44 - sz) // 2), a, font=fl, fill=RED); d.text((x2 + off, y + 6), b, font=fit(d, b, SANS, 36, PW - 100 - x2), fill=INK)
        y += step
    return im


def avatar(path, size):
    """캐릭터 그림에서 머리와 어깨를 잘라 둥근 얼굴 표로 만든다."""
    im = Image.open(path).convert("RGBA"); bb = im.getchannel("A").point(lambda v: 255 if v > 10 else 0).getbbox(); im = im.crop(bb)
    w, h = im.size; side = max(int(w * 0.78), int(h * 0.62))
    if side > w: pad = Image.new("RGBA", (side, h), (0, 0, 0, 0)); pad.paste(im, ((side - w) // 2, 0)); im = pad; w = side
    x0 = (w - side) // 2; c = im.crop((x0, 0, x0 + side, side)).resize((size, size), Image.LANCZOS)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0)); m = Image.new("L", (size, size), 0); ImageDraw.Draw(m).ellipse((0, 0, size - 1, size - 1), fill=255)
    bg = Image.new("RGBA", (size, size), (244, 240, 232, 255)); bg.alpha_composite(c); out.paste(bg, (0, 0), m); return out


def vs_card(head, na, nb, rows, pa=None, pb=None):
    """두 사람(두 쪽)을 나란히 견주는 카드. pa/pb가 있으면 이름 위에 얼굴을 얹는다."""
    im, d = card_base(); center(d, 40, head, F(SANS, 44))
    d.line((PW // 2 - 50, 108, PW // 2 + 50, 108), fill=RED, width=5)
    cl, cr = PW * 0.28, PW * 0.72; fn = F(SANS, 42)
    y = 128
    if pa or pb:
        A = 140
        for p_, cx, col in ((pa, cl, (150, 150, 158)), (pb, cr, RED)):
            if not p_: continue
            av = avatar(p_, A); im.paste(av, (int(cx - A / 2), y), av)
            ImageDraw.Draw(im).ellipse((cx - A / 2 - 2, y - 2, cx + A / 2 + 2, y + A + 2), outline=col, width=4)
        y += A + 8
    center(d, y, na, fn, (70, 70, 80), cx=cl); center(d, y, nb, fn, RED, cx=cr); y += 66
    d.line((PW // 2, 128, PW // 2, PH - 40), fill=(225, 222, 215), width=3)
    n = len(rows); step = min(78, (PH - 40 - y) // max(n, 1))
    for a, b in rows:
        center(d, y, a, fit(d, a, SANS, 34, PW * 0.42), (70, 70, 80), cx=cl); center(d, y, b, fit(d, b, SANS, 34, PW * 0.42), INK, cx=cr); y += step
    return im


def zi_card():
    head, seas, suf = LT.TX[LG]["zi"]
    im, d = card_base(); center(d, 50, head, F(SANS, 46))
    d.line((PW // 2 - 50, 122, PW // 2 + 50, 122), fill=RED, width=5)
    fc, fl = F(SERIF, 130), F(SANS, 34)
    for i, (c, s) in enumerate(zip("子午卯酉", seas)):
        cx = 180 + i * 240
        d.rounded_rectangle((cx - 95, 180, cx + 95, 400), radius=28, fill="white", outline=(232, 110, 150), width=5)
        center(d, 195, c, fc, INK, cx); center(d, 425, s + suf, fl, GREY, cx)
    return im


def hidden_card(head, has, hid, foot):
    """申 [酉] 戌: 가운데 글자는 사주에 없지만 양옆 두 글자가 끼고 있다."""
    im, d = card_base(); center(d, 44, head, fit(d, head, SANS, 42, PW - 120))
    d.line((PW // 2 - 50, 112, PW // 2 + 50, 112), fill=RED, width=5)
    fc, fl = F(SERIF, 130), F(SANS, 34); PINK = (232, 110, 150)
    for i, c in enumerate("申酉戌"):
        cx = PW // 2 + (i - 1) * 270; box = (cx - 105, 150, cx + 105, 390)
        if i == 1:
            d.rounded_rectangle(box, radius=28, fill=(255, 244, 247))
            for k in range(0, 2 * (210 + 240), 26):   # 점선 테두리
                for q in (k, k + 12):
                    pass
            x0, y0, x1, y1 = box; step = 24
            for x in range(x0 + 20, x1 - 20, step): d.line((x, y0, x + 12, y0), fill=PINK, width=5); d.line((x, y1, x + 12, y1), fill=PINK, width=5)
            for y in range(y0 + 20, y1 - 20, step): d.line((x0, y, x0, y + 12), fill=PINK, width=5); d.line((x1, y, x1, y + 12), fill=PINK, width=5)
            center(d, 165, c, fc, (236, 150, 176), cx); center(d, 410, hid, fl, RED, cx)
        else:
            d.rounded_rectangle(box, radius=28, fill="white", outline=(60, 70, 110), width=5)
            center(d, 165, c, fc, INK, cx); center(d, 410, has, fl, GREY, cx)
    for cx in (PW // 2 - 135, PW // 2 + 135):
        center(d, 235, "›" if cx < PW // 2 else "‹", F(SANS, 70), PINK, cx)
    center(d, PH - 110, foot, fit(d, foot, SANS, 38, PW - 140), (60, 60, 68))
    return im


def big_card(big, sub, stage=1):
    im, d = card_base(); fb_ = fit(d, big, SANS, 96, PW - 120, 48); center(d, 170 + (96 - fb_.size) // 2, big, fb_, RED)
    if not stage: return im
    f = F(SANS, 44)
    for i, l in enumerate(wrap2(d, sub, f, PW - 200)): center(d, 335 + i * 64, l, f, INK)   # 부제를 더 진하게
    return im


def title_card(title):
    tag = LT.TX[LG]["tag"]; im, d = card_base(); f0 = F(SANS, 34); tw = d.textlength(tag, font=f0)
    d.rounded_rectangle(((PW - tw) / 2 - 28, 120, (PW + tw) / 2 + 28, 180), radius=30, outline=RED, width=4)
    center(d, 127, tag, f0, RED); y = 225
    for l in title.split("\n"):
        center(d, y, l, fit(d, l, SANS, 78, PW - 120)); y += 104
    d.line((PW // 2 - 60, y + 22, PW // 2 + 60, y + 22), fill=RED, width=6)
    return im


def chapter_card(ch):
    tag, name = LT.CHAP[LG][ch]
    im, d = card_base()
    if tag:
        f0 = F(SANS, 40); tw = d.textlength(tag, font=f0)
        d.rounded_rectangle(((PW - tw) / 2 - 34, 170, (PW + tw) / 2 + 34, 240), radius=35, fill=RED)
        center(d, 178, tag, f0, "white")
    center(d, 285 if tag else 250, name, fit(d, name, SANS, 66, PW - 160))
    return im


def table_card():
    im, d = card_base(); fh, fr, fc = F(SANS, 34), F(SANS, 28), F(SANS, 28)
    rows = LT.TX[LG]["table"]; th = LT.TX[LG]["th"]
    x = [40, 250, 660, PW - 40]; y0 = 50; rh = 96
    d.rounded_rectangle((x[1], y0, x[2] - 8, y0 + 62), radius=14, fill=(238, 236, 230))
    d.rounded_rectangle((x[2], y0, x[3], y0 + 62), radius=14, fill=RED)
    center(d, y0 + 10, th[0], fh, INK, (x[1] + x[2] - 8) // 2); center(d, y0 + 10, th[1], fh, "white", (x[2] + x[3]) // 2)
    y = y0 + 80
    for a, b, c in rows:
        d.text((x[0] + 6, y + 26), a, font=fr, fill=RED)
        d.text((x[1] + 12, y + 26), b, font=fit(d, b, SANS, 28, x[2] - x[1] - 30, 20), fill=(90, 90, 98))
        d.text((x[2] + 12, y + 26), c, font=fit(d, c, SANS, 28, x[3] - x[2] - 24, 20), fill=INK)
        d.line((x[0], y + rh - 6, x[3], y + rh - 6), fill=(230, 226, 218), width=2); y += rh
    return im


def logo_card(line1=None, line2=None, url=False):
    im, d = card_base(); center(d, 110 if line1 else 150, "命鏡", F(SERIF, 150), (30, 40, 90))
    if line1: center(d, 330, line1, F(SANS, 48), RED)
    if line2: center(d, 410, line2, F(SANSR, 32), GREY)
    if url: center(d, 370, "myeonggyeong.com", F(SANS, 52), RED); center(d, 455, LT.TX[LG]["end"], F(SANSR, 32), GREY)
    return im


def chart(kind):
    c = R.chart_card(kind, SANS); im = Image.new("RGB", (PW, PH), CREAM); im.paste(c, ((PW - c.width) // 2, (PH - c.height) // 2)); return im


def load_img(name, dirs):
    for dn in [x for x in dirs] * 2:
        cand = [name + "_" + LG + ".png", name + ".png"] if LG != "ko" else [name + ".png"]
        p = next((os.path.join(dn, c) for c in cand if os.path.exists(os.path.join(dn, c))), None)
        if p and (LG == "ko" or p.endswith("_" + LG + ".png") or not any(os.path.exists(os.path.join(d2, name + "_" + LG + ".png")) for d2 in dirs)):
            im = Image.open(p).convert("RGB"); r = max(BW / im.width, BH / im.height)
            im = im.resize((int(im.width * r) + 1, int(im.height * r) + 1), Image.LANCZOS)
            return im.crop(((im.width - BW) // 2, (im.height - BH) // 2, (im.width - BW) // 2 + BW, (im.height - BH) // 2 + BH))
    raise SystemExit("그림 없음: " + name)


def spec_of(scr):
    """화면 설명 문장 -> (종류, 키). hold는 앞 화면 유지."""
    if scr.startswith(("같은", "이정·서린 기본")): return ("hold", None)
    m = re.search(r"쇼츠 그림.*?\b([SY]\d+)", scr)
    if m: return ("img", m.group(1))
    m = re.search(r"새 그림 (N\d+)", scr)
    if m: return ("img", m.group(1))
    if scr.startswith("명식 카드") and "숨은 도화" in scr: return ("t", "hc")
    if scr.startswith("글자 카드: 숨은 도화"): return ("t", "hid")
    if "세는 기준" in scr: return ("t", "std")
    if "공협" in scr: return ("t", "gong")
    if "식상 + 재성" in scr: return ("t", "sw")
    if scr.startswith("인용 카드"):
        for k in QUOTES:
            if k in scr: return ("quote", k)
    if scr.startswith("제목 카드"): return ("title", None)
    if scr.startswith("정리 표"): return ("table", None)
    if scr.startswith("끝 화면"): return ("end", None)
    if scr.startswith("앱 화면"): return ("logo", None)
    if "도화 표시" in scr: return ("chart", "taohua")
    if "식상 표시" in scr: return ("chart", "shokushou")
    if "뜻이 옮겨 간 길" in scr: return ("t", "yin")
    if "불편할 때" in scr: return ("t", "hard")
    if "댓글" in scr: return ("t", "cta")
    if "도화와 관성" in scr: return ("t", "gwan")
    if "子 午 卯 酉" in scr: return ("t", "zi")
    if "홍염" in scr: return ("t", "hong")
    if "세 가지 모습" in scr: return ("t", "three")
    if "열 명 중" in scr: return ("t", "ten")
    if "다섯 가지" in scr: return ("t", "five")
    if "무당→" in scr: return ("t", "map")
    raise SystemExit("모르는 화면: " + scr)


def quote_card2(o, t, s, stage=1):
    im, d = card_base(); ol = o.split("\n"); fo = min((fit(d, x, SERIF, 64 if len(ol) == 1 else 52, PW - 120, 34) for x in ol), key=lambda f: f.size)
    d.text((70, 60 if len(ol) == 1 else 18), "“", font=F(SERIF, 120 if len(ol) == 1 else 90), fill=(232, 205, 205))
    lh = int(fo.size * 1.35); y0 = 200 - fo.size // 2 if len(ol) == 1 else 118
    for k, x in enumerate(ol): center(d, y0 + k * lh, x, fo)
    yl = 280 if len(ol) == 1 else d.textbbox((0, y0 + (len(ol) - 1) * lh), ol[-1], font=fo)[3] + 22
    if not stage: return im
    d.line((PW // 2 - 50, yl, PW // 2 + 50, yl), fill=RED, width=5)
    ft = F(SANS, 42 if len(ol) == 1 else 38); y = yl + 34
    for l in wrap2(d, t, ft, PW - 160): center(d, y, l, ft, (60, 60, 68)); y += 60
    center(d, PH - 84, s, F(SANSR, 32), GREY); return im


def vis_panel(v, dirs, title):
    k = v["k"]; g = lambda key: v[key][LG] if isinstance(v[key], dict) else v[key]
    if k == "img": return load_img(v["n"], dirs), True
    if ANIM:
        if k == "quote": return [quote_card2(v["o"], g("t"), g("s"), 0), quote_card2(v["o"], g("t"), g("s"))], "rev"
        if k == "list":
            its = g("i")[:v.get("n", len(g("i")))]; return [list_card(g("h"), its, v.get("big", False), m) for m in range(len(its) + 1)], "rev"
        if k == "pair":
            rs = [tuple(r) for r in g("r")]; return [pair_card(g("h"), rs, m) for m in range(len(rs) + 1)], "rev"
        if k == "big": return [big_card(g("b"), g("s"), 0), big_card(g("b"), g("s"))], "rev"
    if k == "quote": return quote_card2(v["o"], g("t"), g("s")), False
    if k == "list": its = g("i"); return list_card(g("h"), its[:v.get("n", len(its))], v.get("big", False)), False
    if k == "pair": return pair_card(g("h"), [tuple(r) for r in g("r")]), False
    if k == "big": return big_card(g("b"), g("s")), False
    if k == "vs":
        pp = lambda key: next((os.path.join(dn, "chars", v[key]) for dn in dirs if v.get(key) and os.path.exists(os.path.join(dn, "chars", v[key]))), None)
        return vs_card(g("h"), g("a"), g("b"), [tuple(r) for r in g("r")], pp("pa"), pp("pb")), False
    if k == "title": return title_card(title), False
    if k == "logo": return logo_card(g("l1"), g("l2")), False
    if k == "end": return logo_card(url=True), False
    if k == "file": return load_img(v["n"], dirs), False
    if k == "saju": return v, "saju"
    raise SystemExit("모르는 vis: " + k)


SAJU_TX = {"ko": ("내 사주에서 역마 찾기", ["시주", "일주", "월주", "연주"], "역마", "태어난 해의 글자 子 → 寅이 역마", "일주의 글자 午 → 申이 역마"),
           "ja": ("命式で駅馬を探す", ["時柱", "日柱", "月柱", "年柱"], "駅馬", "生まれ年の字 子 → 寅が駅馬", "日柱の字 午 → 申が駅馬"),
           "zh-TW": ("在八字裡找驛馬", ["時柱", "日柱", "月柱", "年柱"], "驛馬", "出生年的地支 子 → 寅是驛馬", "日柱的地支 午 → 申是驛馬")}
PILLARS = [("丙", "申"), ("丙", "午"), ("戊", "寅"), ("庚", "子")]


def saju_card(tm, steps, size=(PW, PH)):
    K = 3; Wc, Hc = PW * K, PH * K
    im = Image.new("RGB", (Wc, Hc), CREAM); d = ImageDraw.Draw(im)
    head, labs, tag, c1, c2 = SAJU_TX[LG]; BLUE = (60, 130, 205)
    def ctr(y, text, font, fill=INK, cx=Wc // 2): d.text((cx - d.textlength(text, font=font) / 2, y), text, font=font, fill=fill)
    def glyph(cx, y0, y1, ch, font, fill):
        bb = d.textbbox((0, 0), ch, font=font); gw, gh = bb[2] - bb[0], bb[3] - bb[1]
        d.text((cx - gw / 2 - bb[0], (y0 + y1) / 2 - gh / 2 - bb[1]), ch, font=font, fill=fill)
    ctr(26 * K, head, F(SANS, 44 * K))
    cw, gp = 166, 44; x0 = (PW - (4 * cw + 3 * gp)) // 2; fz = F(SERIF, 84 * K); fl = F(SANS, 28 * K)
    u1 = ease((tm - steps[0]) / 0.3) if tm >= steps[0] else 0; u2 = ease((tm - steps[1]) / 0.3) if tm >= steps[1] else 0
    act = {3: ("base", u1), 2: ("yima", u1), 1: ("base", u2), 0: ("yima", u2)}
    T1, T2 = 140, 254; B1, B2 = 266, 380
    xs = []
    for i, (g_, z_) in enumerate(PILLARS):
        x = x0 + i * (cw + gp); cx = x + cw // 2; xs.append(cx)
        ctr(98 * K, labs[i], fl, GREY, cx=cx * K)
        d.rounded_rectangle([x * K, T1 * K, (x + cw) * K, T2 * K], 18 * K, fill="white", outline=(225, 222, 215), width=3 * K)
        glyph(cx * K, T1 * K, T2 * K, g_, fz, INK)
        kind, u = act[i]
        if kind == "yima" and u > 0: fill = tuple(int(255 + (c - 255) * u) for c in (250, 222, 222)); ol = RED; w = 3 + 4 * u
        elif kind == "base" and u > 0: fill = tuple(int(255 + (c - 255) * u) for c in (225, 238, 250)); ol = BLUE; w = 3 + 4 * u
        else: fill, ol, w = "white", (225, 222, 215), 3
        d.rounded_rectangle([x * K, B1 * K, (x + cw) * K, B2 * K], 18 * K, fill=fill, outline=ol, width=int(w * K))
        glyph(cx * K, B1 * K, B2 * K, z_, fz, RED if (kind == "yima" and u > 0.5) else INK)
        if kind == "yima" and u > 0:
            ft = F(SANS, 26 * K); tw = d.textlength(tag, font=ft) / K
            d.rounded_rectangle([(cx - tw / 2 - 16) * K, (B2 + 10) * K, (cx + tw / 2 + 16) * K, (B2 + 48) * K], 19 * K, fill=RED)
            bb = d.textbbox((0, 0), tag, font=ft); d.text((cx * K - (bb[2] + bb[0]) / 2, (B2 + 29) * K - (bb[3] + bb[1]) / 2), tag, font=ft, fill="white")
    def arrow(a, b, u, col):
        if u <= 0: return
        xa, xb = xs[a], xs[b]; ya = B2 + 8; dip = 46; pts = []
        sx = xa + (xb - xa) * 0.0; ex_ = xb + (36 if xa > xb else -36)
        n = 40; m = max(2, int(n * u))
        for j in range(m + 1):
            q = j / n; pts.append(((sx + (ex_ - sx) * q) * K, (ya + 10 + dip * math.sin(math.pi * q)) * K))
        d.line(pts, fill=col, width=6 * K, joint="curve")
        r = 3 * K; d.ellipse([pts[0][0] - r, pts[0][1] - r, pts[0][0] + r, pts[0][1] + r], fill=col)
        if u > 0.97:
            (px, py), (qx, qy) = pts[-3], pts[-1]; ang = math.atan2(qy - py, qx - px); L = 22 * K; Wd = 13 * K
            tip = (qx + math.cos(ang) * 8 * K, qy + math.sin(ang) * 8 * K)
            bl = (tip[0] - math.cos(ang) * L, tip[1] - math.sin(ang) * L)
            nx, ny = -math.sin(ang), math.cos(ang)
            d.polygon([tip, (bl[0] + nx * Wd, bl[1] + ny * Wd), (bl[0] - nx * Wd, bl[1] - ny * Wd)], fill=col)
    arrow(3, 2, u1, BLUE); arrow(1, 0, u2, BLUE)
    fc = F(SANS, 32 * K)
    if u1 > 0: ctr(486 * K, c1, fc, BLUE)
    if u2 > 0: ctr(536 * K, c2, fc, BLUE)
    return im.resize(size, Image.LANCZOS)



GWAN_TX = {"ko": ("갑목 일간의 관성 찾기", ["시주", "일주", "월주", "연주"], "나", "관성", "甲 = 큰 나무, 나 (일간)", "나무를 다듬는 쇠 庚·辛·申·酉 → 관성"),
           "ja": ("甲木の日干で官星を探す", ["時柱", "日柱", "月柱", "年柱"], "自分", "官星", "甲＝大きな木、自分（日干）", "木を整える金 庚・辛・申・酉 → 官星"),
           "zh-TW": ("甲木日主找官星", ["時柱", "日柱", "月柱", "年柱"], "我", "官星", "甲＝大樹，就是我（日主）", "修整樹木的金 庚・辛・申・酉 → 官星")}
GWAN_P = [("辛", "未"), ("甲", "申"), ("辛", "巳"), ("乙", "酉")]
GWAN_HI = {(0, 0), (0, 2), (1, 1), (1, 3)}


def gwan_card(tm, steps, size=(PW, PH)):
    K = 3; Wc, Hc = PW * K, PH * K
    im = Image.new("RGB", (Wc, Hc), CREAM); d = ImageDraw.Draw(im)
    head, labs, tme, tgw, c1, c2 = GWAN_TX[LG]; BLUE = (60, 130, 205); PUR = (140, 95, 190)
    def ctr(y, text, font, fill=INK, cx=Wc // 2): d.text((cx - d.textlength(text, font=font) / 2, y), text, font=font, fill=fill)
    def glyph(cx, y0, y1, ch, font, fill):
        bb = d.textbbox((0, 0), ch, font=font); gw, gh = bb[2] - bb[0], bb[3] - bb[1]
        d.text((cx - gw / 2 - bb[0], (y0 + y1) / 2 - gh / 2 - bb[1]), ch, font=font, fill=fill)
    def pill(cx, y, text, col):
        ft = F(SANS, 24 * K); tw = d.textlength(text, font=ft) / K
        d.rounded_rectangle([(cx - tw / 2 - 14) * K, y * K, (cx + tw / 2 + 14) * K, (y + 36) * K], 18 * K, fill=col)
        bb = d.textbbox((0, 0), text, font=ft); d.text((cx * K - (bb[2] + bb[0]) / 2, (y + 18) * K - (bb[3] + bb[1]) / 2), text, font=ft, fill="white")
    ctr(26 * K, head, F(SANS, 44 * K))
    cw, gp = 166, 44; x0 = (PW - (4 * cw + 3 * gp)) // 2; fz = F(SERIF, 84 * K); fl = F(SANS, 28 * K)
    u1 = ease((tm - steps[0]) / 0.3) if tm >= steps[0] else 0; u2 = ease((tm - steps[1]) / 0.3) if tm >= steps[1] else 0
    rows = [(140, 254), (266, 380)]
    for i, (g_, z_) in enumerate(GWAN_P):
        x = x0 + i * (cw + gp); cx = x + cw // 2
        ctr(98 * K, labs[i], fl, GREY, cx=cx * K)
        for r, ch in enumerate((g_, z_)):
            y0, y1 = rows[r]
            if r == 0 and i == 1 and u1 > 0: u, col, bg = u1, BLUE, (225, 238, 250)
            elif (r, i) in GWAN_HI and u2 > 0: u, col, bg = u2, PUR, (236, 226, 248)
            else: u, col, bg = 0, None, None
            fill = tuple(int(255 + (c - 255) * u) for c in bg) if u else "white"
            d.rounded_rectangle([x * K, y0 * K, (x + cw) * K, y1 * K], 18 * K, fill=fill, outline=col if u else (225, 222, 215), width=int((3 + 4 * u) * K))
            glyph(cx * K, y0 * K, y1 * K, ch, fz, col if (u > 0.5) else INK)
    if u2 > 0:
        for (r, i) in GWAN_HI:
            if r == 1: pill(x0 + i * (cw + gp) + cw // 2, 392, tgw, PUR)
    fc = F(SANS, 32 * K)
    if u1 > 0: ctr(470 * K, c1, fc, BLUE)
    if u2 > 0: ctr(524 * K, c2, fc, PUR)
    return im.resize(size, Image.LANCZOS)

def cover(im, size, z=1.0):
    iw, ih = im.size; s_ = max(size[0] / iw, size[1] / ih) * z; cw, ch = size[0] / s_, size[1] / s_
    x0, y0 = (iw - cw) / 2, (ih - ch) / 2; return im.resize(size, Image.BICUBIC, box=(x0, y0, x0 + cw, y0 + ch))


def outlined(d, xy, text, font, fill, stroke=(255, 255, 255), sw=6):
    d.text(xy, text, font=font, fill=fill, stroke_width=sw, stroke_fill=stroke)


def hook_frame(tm):
    hk = G["hook"]; n = len(hk["cuts"]); i = int(tm // hk["dur"])
    if i < n:
        c = hk["cuts"][i]; u = (tm - i * hk["dur"]) / hk["dur"]
        key = ("hk", i)
        if key not in G["MARK"]: G["MARK"][key] = load_img(c["n"], G["dirs"]).convert("RGB")
        im = cover(G["MARK"][key], (W, H), 1.0 + 0.08 * u)
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 0)); sd = ImageDraw.Draw(sh)
        for y in range(600, H, 4): sd.rectangle([0, y, W, y + 4], fill=(0, 0, 0, int(150 * (y - 600) / (H - 600))))
        im = im.convert("RGBA"); im.alpha_composite(sh); im = im.convert("RGB"); d = ImageDraw.Draw(im)
        txt = c["t"][LG]; q = ease(u * hk["dur"] / 0.22); fs = int(96 * (0.8 + 0.2 * q)); f = F(SANS, fs)
        while d.textlength(txt, font=f) > W - 160: fs -= 4; f = F(SANS, fs)
        tw = d.textlength(txt, font=f); outlined(d, ((W - tw) / 2, 860 - fs / 2), txt, f, "white", (20, 20, 26), 8)
        if u * hk["dur"] < 0.12 and i > 0: im = Image.blend(cover(G["MARK"].get(("hk", i - 1), im), (W, H), 1.08), im, u * hk["dur"] / 0.12)
        return im
    # 제목: 첫 그림 위에 은은하게 (흰 화면으로 튀지 않게)
    u = tm - n * hk["dur"]; q = ease(u / 0.6)
    if "ttl_bg" not in G["MARK"]:
        from PIL import ImageFilter
        b = cover(load_img(hk["cuts"][0]["n"], G["dirs"]).convert("RGB"), (W, H)).filter(ImageFilter.GaussianBlur(14))
        G["MARK"]["ttl_bg"] = Image.blend(b, Image.new("RGB", (W, H), CREAM), 0.62)
    im = G["MARK"]["ttl_bg"].copy(); d = ImageDraw.Draw(im)
    tag = LT.TX[LG]["tag"]; ft = F(SANS, 42); tw = d.textlength(tag, font=ft); ty = 300 + int(20 * (1 - q))
    d.rounded_rectangle([(W - tw) / 2 - 32, ty, (W + tw) / 2 + 32, ty + 68], 34, fill=RED); d.text(((W - tw) / 2, ty + 8), tag, font=ft, fill="white")
    lines = G["sc"]["title"][LG].split("\n"); fs = 112; f = F(SANS, fs)
    while max(d.textlength(l, font=f) for l in lines) > W - 220: fs -= 4; f = F(SANS, fs)
    y = 430 + int(30 * (1 - q))
    for l in lines:
        tw = d.textlength(l, font=f); outlined(d, ((W - tw) / 2, y), l, f, INK, (255, 255, 255), 6); y += int(fs * 1.28)
    d.rectangle([W / 2 - 80 * q, y + 30, W / 2 + 80 * q, y + 38], fill=RED)
    first = cover(G["MARK"][("hk", n - 1)] if ("hk", n - 1) in G["MARK"] else load_img(hk["cuts"][-1]["n"], G["dirs"]).convert("RGB"), (W, H), 1.08)
    if u < 0.35: im = Image.blend(first, im, u / 0.35)
    return im


def chapter_overlay(im, tm):
    for t0, c in G["chmarks"]:
        if c in ("여는 말", "미리 보기") or not (t0 - 0.1 <= tm < t0 + 2.4): continue
        u = tm - t0; a = min(1, max(0, (u + 0.1) / 0.3)) * min(1, max(0, (2.4 - u) / 0.35))
        if c not in G["CHBG"]:
            nm = None
            for t_, sp in G["scenes"]:
                if t_ >= t0:
                    if sp[0] == "img": nm = sp[1]; break
                    if sp[0] == "v" and sp[1]["k"] == "img": nm = sp[1]["n"]; break
            bg = Image.new("RGB", (W, H), CREAM)
            if nm: bg = Image.blend(cover(load_img(nm, G["dirs"]).convert("RGB"), (W, H)), bg, 0.8)
            G["CHBG"][c] = bg
        ov = G["CHBG"][c].copy(); d = ImageDraw.Draw(ov); tag, name = LT.CHAP[LG][c]; q = ease(u / 0.5); dx = int(80 * (1 - q))
        ft = F(SANS, 64); tw = d.textlength(tag, font=ft); d.text(((W - tw) / 2 - dx, 340), tag, font=ft, fill=RED)
        fn = fit(d, name, SANS, 100, W - 240, 50); tw = d.textlength(name, font=fn); d.text(((W - tw) / 2 + dx, 450), name, font=fn, fill=INK)
        d.rectangle([W / 2 - 90 * q, 610, W / 2 + 90 * q, 618], fill=RED)
        return Image.blend(im, ov, a)
    return im


def mark_img(kind):
    M = G["MARK"]
    if kind in M: return M[kind]
    K = 4; Z = 150 * K
    im = Image.new("RGBA", (Z, Z), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    if kind in ("!", "?"):
        f = F(SANS, 120 * K); col = RED if kind == "!" else (70, 140, 210)
        bb = d.textbbox((0, 0), kind, font=f, stroke_width=7 * K)
        d.text(((Z - (bb[2] - bb[0])) / 2 - bb[0], (Z - (bb[3] - bb[1])) / 2 - bb[1]), kind, font=f, fill=col, stroke_width=7 * K, stroke_fill="white")
    elif kind == "spark":
        for cx, cy, r in ((80, 70, 46), (34, 34, 22), (122, 118, 20)):
            pts = []
            for j in range(8):
                ang = j * math.pi / 4; rr = r if j % 2 == 0 else r * 0.32; pts.append(((cx + rr * math.cos(ang)) * K, (cy + rr * math.sin(ang)) * K))
            d.polygon(pts, fill=(250, 196, 40), outline="white", width=4 * K)
    elif kind == "sweat":
        pts = [(75 * K, 20 * K)] + [((75 + 30 * math.sin(a_)) * K, (95 - 30 * math.cos(a_)) * K) for a_ in np.linspace(0.9, 2 * math.pi - 0.9, 60)]
        d.polygon(pts, fill=(140, 200, 240), outline="white", width=5 * K); d.ellipse([60 * K, 80 * K, 72 * K, 95 * K], fill="white")
    M[kind] = im; return im


def build_panel(sp, dirs, title):
    k, v = sp
    if k == "v": return vis_panel(v, dirs, title)
    if k == "img": return load_img(v, dirs), True
    if k == "quote": return quote_card(v), False
    if k == "title": return title_card(title), False
    if k == "table": return table_card(), False
    if k == "end": return logo_card(url=True), False
    T = LT.TX[LG]
    if k == "logo": return logo_card(*T["logo"]), False
    if k == "chart": return chart(v), False
    if k == "chapter": return chapter_card(v), False
    if v == "zi": return zi_card(), False
    if v in ("hong",): return pair_card(T[v][0], [(a, b, False) for a, b in T[v][1]]), False
    if v in ("map", "yin"): return pair_card(T[v][0], [(a, b, True) for a, b in T[v][1]]), False
    if v in ("three", "five", "hard"): return list_card(*T[v]), False
    if v == "cta": return list_card(*T[v], big=True), False
    if v in ("ten", "gwan", "hid", "gong"): return big_card(*T[v]), False
    if v == "std": return pair_card(T[v][0], [(a, b, False) for a, b in T[v][1]]), False
    if v == "sw": return pair_card(T[v][0], [(a, b, True) for a, b in T[v][1]]), False
    if v == "hc": return hidden_card(*T[v]), False

def _qsplit(text, pat):
    """따옴표 안에서는 나누지 않고, 닫는 따옴표는 앞 조각에 붙인다.
    문장 끝 부호로 끝난 인용이 닫히면 거기서 나눈다(일본어 と·って, 한국어 작은따옴표 인용은 이어 둔다)."""
    OPEN, CLOSE = "「『“（《", "」』”）》"
    out, cur, depth, i, n = [], "", 0, 0, len(text)
    sq = dq = False
    while i < n:
        c = text[i]; cur += c; i += 1
        closed = False
        if c in OPEN: depth += 1
        elif c in CLOSE: depth = max(0, depth - 1); closed = depth == 0
        elif c == '"': dq = not dq; closed = not dq
        elif c == "'" and LG == "ko": sq = not sq; closed = False
        inq = depth > 0 or dq or sq
        if inq: continue
        nxt = text[i] if i < n else ""
        if closed:
            body = cur.rstrip(CLOSE + '"')
            if not re.match(pat, body[-1:] or " ") or not nxt: continue
            if LG == "ja" and nxt in "とっ": continue
            if nxt == "," or nxt == "、" or nxt == "，": continue
            out.append(cur.strip()); cur = ""; continue
        if re.match(pat, c):
            if nxt in CLOSE + '"': continue
            if nxt == " " or (nxt and not c.isascii()):
                out.append(cur.strip()); cur = ""
    if cur.strip(): out.append(cur.strip())
    return [p for p in out if p]


def chunks(text, maxc=44):
    """자막을 문장 단위로 나누고, 긴 문장은 쉼표에서 한 번 더 나눈다. 따옴표 안은 자르지 않는다."""
    parts = _qsplit(text, r"[.?!。？！]")
    out = []
    for p in parts:
        if len(p) <= maxc: out.append(p); continue
        segs = _qsplit(p, r"[,、，]"); cur = ""; sp = " " if LG == "ko" else ""
        for s in segs:
            if cur and len(cur) + len(s) + 1 > maxc: out.append(cur); cur = s
            else: cur = (cur + sp + s).strip()
        if cur: out.append(cur)
    merged = []
    for c in out:  # 너무 짧은 조각은 앞과 합침
        if merged and len(merged[-1]) + len(c) + 1 <= maxc and len(c) < 12: merged[-1] += (" " if LG == "ko" else "") + c
        else: merged.append(c)
    return merged


def wrap2(d, text, font, maxw):
    ls = _wrap2(d, text, font, maxw)
    for i in range(len(ls) - 1):   # 命鏡은 두 줄로 나누지 않는다
        if ls[i].endswith("命") and ls[i + 1].startswith("鏡"): ls[i] = ls[i][:-1].rstrip(); ls[i + 1] = "命" + ls[i + 1]
    return ls


def _wrap2(d, text, font, maxw):
    """자막 줄바꿈. 일본어·중국어는 문장부호나 조사 뒤에서만 끊어 낱말이 갈리지 않게 한다."""
    if LG == "ko": return R.wrap(d, text, font, maxw)
    if d.textlength(text, font=font) <= maxw: return [text]
    n = len(text); kana = lambda c: "\u3040" <= c <= "\u309f"
    def cands(level):
        out = []
        for i in range(2, n - 1):
            a, b = text[i - 1], text[i]
            if b in "、。，！？」』）》…": continue
            if level == 0 and a in "、，。！？：；": out.append(i)
            elif level == 1 and LG == "ja" and a in "はがをにでともへ" and not kana(b): out.append(i)
            elif level == 2 and LG == "ja" and kana(a) and not kana(b): out.append(i)
            elif level == 3: out.append(i)
        return out
    for level in range(4):
        ok = [i for i in cands(level) if d.textlength(text[:i], font=font) <= maxw and d.textlength(text[i:], font=font) <= maxw]
        if ok:
            i = min(ok, key=lambda k: abs(d.textlength(text[:k], font=font) - d.textlength(text[k:], font=font)))
            return [text[:i], text[i:]]
    return R.wrap(d, text, font, maxw)


G = {}
SPEED = float(os.environ.get("SPEED", "1"))   # 말 속도 배율 (음높이는 그대로)


def tempo(a, rate, f):
    p = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "f32le", "-ar", str(rate), "-ac", "1", "-i", "-", "-af", f"atempo={f}",
                        "-f", "f32le", "-ar", str(rate), "-ac", "1", "-"], input=a.astype(np.float32).tobytes(), capture_output=True, check=True)
    return np.frombuffer(p.stdout, dtype=np.float32).copy()


def bed(total, marks):
    """배경음(이어 붙임, 겹쳐 넘김)과 장 카드 효과음을 48k 스테레오로 만든다."""
    def load(path):
        p = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path, "-f", "f32le", "-ar", "48000", "-ac", "2", "-"], capture_output=True, check=True)
        return np.frombuffer(p.stdout, dtype=np.float32).reshape(-1, 2).copy()
    sr = 48000; n = int(total * sr); out = np.zeros((n, 2), np.float32)
    bgm = os.environ.get("BGM"); sfx = os.environ.get("SFX")
    if bgm:
        m = load(bgm); x = int(3.0 * sr); g = 10 ** (float(os.environ.get("BGM_DB", "-19")) / 20)
        fi = np.sin(np.linspace(0, np.pi / 2, x))[:, None]; fo = np.cos(np.linspace(0, np.pi / 2, x))[:, None]
        pos = 0; first = True
        while pos < n:
            c = m.copy()
            if not first: c[:x] *= fi
            c[-x:] *= fo
            k = min(len(c), n - pos); out[pos:pos + k] += c[:k] * g; pos += len(c) - x; first = False
        a = int(2.0 * sr); out[:a] *= np.linspace(0, 1, a)[:, None]
        z = int(4.0 * sr); out[-z:] *= np.linspace(1, 0, z)[:, None]
    sd = os.environ.get("SFXDIR")
    if sd:
        cache = {}
        for t, nm in marks:
            if nm not in cache:
                e = load(os.path.join(sd, nm + ".mp3")); m_ = np.abs(e).max(axis=1)
                k0 = np.where(m_ > 0.02)[0]; e = e[max(0, (k0[0] if len(k0) else 0) - int(0.01 * sr)):]
                e = e[:int(SFXLEN.get(nm, 1.0) * sr)].copy(); f = int(len(e) * 0.35); e[-f:] *= np.linspace(1, 0, f)[:, None]
                e *= SFXGAIN.get(nm, 0.25) / max(1e-6, float(np.abs(e).max())); cache[nm] = e
            e = cache[nm]; p0 = int(max(0, t) * sr); k = min(len(e), n - p0)
            if k > 0: out[p0:p0 + k] += e[:k]
    return out, sr


SFXGAIN = {"pop": 0.26, "whoosh": 0.24, "whoosh_big": 0.28, "ding": 0.22, "surprise": 0.28, "click": 0.16, "tick": 0.20,
           "impact": 0.42, "rimshot": 0.28, "drum": 0.30, "arrow": 0.24}
SFXLEN = {"pop": 0.5, "whoosh": 0.6, "whoosh_big": 1.1, "ding": 1.4, "surprise": 0.7, "click": 0.3, "tick": 0.35,
          "impact": 2.2, "rimshot": 1.6, "drum": 1.5, "arrow": 0.6}


def prepare(script, voice_dir, sprite_dir, dirs, gap, lang='ko'):
    global LG; LG = lang
    sc = json.load(open(script, encoding="utf-8")); rate = 24000; clips = []
    if "chapters" in sc: LT.CHAP[LG].update({k: tuple(v[LG]) for k, v in sc["chapters"].items()})
    if "tag" in sc: LT.TX[LG]["tag"] = sc["tag"][LG]
    for i, ln in enumerate(sc["lines"]):
        a, rate = R.load_wav(os.path.join(voice_dir, f"{ln.get('file', i+1):02d}.wav"))
        k = np.where(np.abs(a) > 0.01)[0]
        if len(k): a = a[max(0, k[0] - int(rate * 0.03)):k[-1] + int(rate * 0.12)]
        sp = float(os.environ.get("SPEED_" + ln["who"].upper(), SPEED))
        if sp != 1.0: a = tempo(a, rate, sp)
        fr = int(rate * 0.02); env = np.array([np.sqrt((a[j:j + fr] ** 2).mean()) for j in range(0, len(a) - fr, fr)])
        act = env[env > 0.02]
        if len(act):
            g = min(0.11 / np.sqrt((act ** 2).mean()), 0.95 / max(np.abs(a).max(), 1e-6)); a = (a * g).astype(np.float32)
        clips.append((ln, a))
    # 타임라인: 장이 바뀌면 장 카드만 보이는 쉼을 둔다
    hk = sc.get("hook"); HK = (len(hk["cuts"]) * hk["dur"] + hk["title_dur"]) if hk else 0.0
    CH = 2.4; LEAD = 0.5 if hk else 1.2; t = LEAD + HK; seg = []; audio = [np.zeros(int((LEAD + HK) * rate), np.float32)]; scenes = []; chap = None; chmarks = []
    for ln, a in clips:
        if ln["chapter"] != chap:
            chap = ln["chapter"]; chmarks.append((t, chap))
            if chap not in ("여는 말", "미리 보기"):
                scenes.append((t, ("chapter", chap))); audio.append(np.zeros(int(CH * rate), np.float32)); t += CH
        sp = ("v", ln["vis"]) if "vis" in ln else spec_of(ln["screen"])
        if sp[0] != "hold": scenes.append((t - 0.05, sp))
        d = len(a) / rate
        if "vis2" in ln:   # 한 줄 안에서 그림 바꾸기: 나눔 글자가 나오는 지점에서 두 번째 그림으로
            txt = ln[LG]; mk = ln["vis2"]["at"][LG]; j = txt.find(mk)
            fr = (j / max(1, len(txt))) if j > 0 else 0.5
            scenes.append((t + d * fr, ("v", ln["vis2"]["vis"])))
        seg.append((t, t + d, ln, a)); audio += [a, np.zeros(int(gap * rate), np.float32)]; t += d + gap
    total = t + 4.0; audio.append(np.zeros(int(4.0 * rate), np.float32))
    # 같은 화면이 이어지면 하나로
    sc2 = []
    for s in scenes:
        if sc2 and sc2[-1][1] == s[1]: continue
        sc2.append(s)
    # 크게 보기 구간: 이정이 그림 위에서 길게 설명하는 곳(연속된 이정 줄은 하나로)
    def scene_at(tt):
        k_ = 0
        for k2, s2 in enumerate(sc2):
            if tt >= s2[0]: k_ = k2
        return sc2[k_][1]
    spans = []; cur_ = None
    for i_, (st, en, ln, a_) in enumerate(seg):
        isimg = lambda sp_: sp_[0] == "img" or (sp_[0] == "v" and sp_[1]["k"] == "img")
        ok = ln["who"] == "ijeong" and isimg(scene_at(st + 0.1)) and isimg(scene_at(en - 0.1))
        if ok:
            nxt = seg[i_ + 1][0] if i_ + 1 < len(seg) else en
            if cur_ and st - cur_[1] < gap + 0.2: cur_[1] = nxt
            else:
                if cur_: spans.append(cur_)
                cur_ = [st, nxt]
        elif cur_: spans.append(cur_); cur_ = None
    if cur_: spans.append(cur_)
    solo = []
    for a0, a1 in spans:
        if a1 - a0 >= SOLO_MIN and (not solo or a0 - solo[-1][1] >= SOLO_GAP): solo.append((a0, a1))
    # 효과음 자리
    ev = []
    if hk:
        for i_ in range(len(hk["cuts"])): ev.append((i_ * hk["dur"], "whoosh"))
        ev.append((len(hk["cuts"]) * hk["dur"], "impact"))
    for t0, c in chmarks:
        if c != "여는 말": ev.append((t0 - 0.05, "whoosh_big"))
    for a0, a1 in solo: ev.append((a0 - 0.05, "whoosh"))
    saju = {}
    for st, en, ln, a_ in seg:
        if "sfx" in ln: ev.append((st + ln.get("sfx_at", 0.0), ln["sfx"]))
        if "pop" in ln: ev.append((st + 0.3, "pop"))
        v_ = ln.get("vis")
        if v_ and v_.get("k") == "saju":
            d_ = en - st; saju[round(st - 0.05, 3)] = [st + d_ * x for x in v_["steps"]]
            for x in v_["steps"]: ev.append((st + d_ * x, "tick"))
    chs = {round(t0, 3) for t0, c in chmarks}
    for k_, (t0, sp_) in enumerate(sc2):
        card = sp_[0] in ("quote", "t", "table", "title", "logo") or (sp_[0] == "v" and sp_[1]["k"] not in ("img", "saju"))
        if card and sp_[0] != "chapter" and not any(abs(t0 - c_) < 0.3 for c_ in chs): ev.append((t0, "click"))
    G.update(hook=hk, HK=HK, ev=sorted(ev), saju=saju)
    G.update(sc=sc, rate=rate, seg=seg, total=total, scenes=sc2, solo=solo, chmarks=chmarks, audio=np.concatenate(audio),
             sprite_dir=sprite_dir, dirs=dirs, gap=gap)


def init_draw():
    sd = G["sprite_dir"]
    def spr(name, maxw=350, maxh=520):
        ims = [Image.open(os.path.join(sd, f)).convert("RGBA") for f in sorted(os.listdir(sd)) if f.startswith(name)]
        bb = [im.getchannel("A").point(lambda v: 255 if v > 10 else 0).getbbox() for im in ims]
        box = (min(b[0] for b in bb), min(b[1] for b in bb), max(b[2] for b in bb), max(b[3] for b in bb))
        out = []
        for im in ims:
            c = im.crop(box); s = min(maxh / c.height, maxw / c.width)
            out.append(c.resize((int(c.width * s), int(c.height * s)), Image.LANCZOS))
        BOXS[name] = (box, s)
        return out
    BOXS = {}
    S = {"ijeong": spr("ijeong"), "seorin": spr("seorin")}
    FACE = {"ijeong": {}, "seorin": {}}; xd = os.environ.get("SPRX")
    if xd:
        for fn in sorted(os.listdir(xd)):
            who, nm = fn[:-4].split("-", 1); box, s_ = BOXS[who]; im = Image.open(os.path.join(xd, fn)).convert("RGBA")
            b2 = im.getchannel("A").point(lambda v: 255 if v > 10 else 0).getbbox()
            u = (min(box[0], b2[0]), min(box[1], b2[1]), max(box[2], b2[2]), max(box[3], b2[3])); c = im.crop(u)
            FACE[who][nm] = (c.resize((int(c.width * s_), int(c.height * s_)), Image.LANCZOS), int((u[0] - box[0]) * s_), int((u[1] - box[1]) * s_))
    BOT = 1012
    pos = {"ijeong": ((PX - S["ijeong"][0].width) // 2 + 6, BOT - S["ijeong"][0].height),
           "seorin": (PX + PW + (W - PX - PW - S["seorin"][0].width) // 2 - 6, BOT - S["seorin"][0].height)}
    title = G["sc"]["title"][LG]
    panels = [build_panel(sp, G["dirs"], title) for _, sp in G["scenes"]]
    G["sc_kind"] = [(sp[1].get("k") if sp[0] == "v" and isinstance(sp[1], dict) else sp[0]) for _, sp in G["scenes"]]
    mask = Image.new("L", (PW, PH), 0); ImageDraw.Draw(mask).rounded_rectangle([0, 0, PW - 1, PH - 1], radius=30, fill=255)
    bg = Image.new("RGB", (W, H), "white"); d = ImageDraw.Draw(bg)
    sh = Image.new("RGB", (W, H), "white"); ImageDraw.Draw(sh).rounded_rectangle([PX - 3, PY - 3, PX + PW + 3, PY + PH + 3], radius=33, fill=(232, 230, 226))
    bg = sh
    d = ImageDraw.Draw(bg); foot = "命鏡  myeonggyeong.com"; ff_ = F(SANS, 28)
    d.text(((W - d.textlength(foot, font=ff_)) / 2, H - 50), foot, font=ff_, fill=(130, 130, 136))
    random.seed(7); blinks = {k: set() for k in S}
    for k in S:
        tt = random.uniform(1, 3)
        while tt < G["total"]:
            for j in range(4): blinks[k].add(int(tt * FPS) + j)
            tt += random.uniform(4.5, 7.5) if k == "ijeong" else random.uniform(3.0, 5.0)
    # 자막 조각과 시각
    subs = []; subkey = {}
    fsub = F(SANS, 44); dd = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    for st, en, ln, a in G["seg"]:
        cs = chunks(ln[LG], 44 if LG == "ko" else 40); tot = sum(len(c) for c in cs); t0 = st
        for i, c in enumerate(cs):
            t1 = en + G["gap"] if i == len(cs) - 1 else t0 + (en - st) * len(c) / tot
            hk = None
            for cand in (ln.get("hl", {}).get(LG, []) if isinstance(ln.get("hl"), dict) else []) + ([ln["pop"][LG]] if "pop" in ln else []):
                if cand and cand in c: hk = cand; break
            if hk: subkey[len(subs)] = hk
            subs.append((t0, t1, ln["who"], wrap2(dd, c, fsub, SUBX1 - SUBX0 - 90))); t0 = t1
    G.update(FACE=FACE, MARK={}, CHBG={}, subkey=subkey)
    G.update(S=S, pos=pos, panels=panels, mask=mask, bg=bg, blinks=blinks, subs=subs, fsub=fsub, fname=F(SANS, 32), fch=F(SANS, 28), cache={})


def zoomed(im, z, size=(PW, PH), pan=0.0):
    iw, ih = im.size; cw, ch = iw / z, ih / z; x0 = (iw - cw) / 2 * (1 + pan); y0 = (ih - ch) / 2
    return im.resize(size, Image.BICUBIC, box=(x0, y0, x0 + cw, y0 + ch))


def ease(x): x = min(1, max(0, x)); return 1 - (1 - x) ** 3


def solo_amt(tm):
    for a0, a1 in G["solo"]:
        if a0 <= tm <= a1:
            if tm < a0 + TR: return ease((tm - a0) / TR)
            if tm > a1 - TR: return ease((a1 - tm) / TR)
            return 1.0
    return 0.0


def panel_at(tm, size=(PW, PH)):
    sc = G["scenes"]; idx = 0
    for k, s in enumerate(sc):
        if tm >= s[0]: idx = k
    def get(k, t):
        im, zoom = G["panels"][k]
        st = sc[k][0]
        if zoom == "saju":
            stp = G["saju"].get(round(st, 3)) or next(iter(G["saju"].values()))
            base = (gwan_card if G['sc'].get('saju_mode') == 'gwan' else saju_card)(t, stp, size)
            pop = (t - st) / 0.28
            if pop < 1:
                sc_ = 0.9 + 0.1 * ease(pop); cv = Image.new("RGB", size, CREAM)
                sm = base.resize((int(size[0] * sc_), int(size[1] * sc_)), Image.BICUBIC); cv.paste(sm, ((size[0] - sm.width) // 2, (size[1] - sm.height) // 2)); return cv
            return base
        if zoom == "rev":   # 카드: 줄이 하나씩 나타난다
            ims = im; en = sc[k + 1][0] if k + 1 < len(sc) else G["total"]; D = max(0.8, en - st); n = len(ims) - 1
            first = 0.35 if n > 1 else min(1.2, D * 0.3); gap_ = min(1.8, max(0.5, (D * 0.6 - first) / max(1, n)))
            stamps = [st + first + i * gap_ for i in range(n)]
            m = sum(1 for x in stamps if t >= x); base = ims[m]
            if m < n and m > 0 and False: pass
            if m > 0 and t - stamps[m - 1] < 0.3: base = Image.blend(ims[m - 1], ims[m], ease((t - stamps[m - 1]) / 0.3))
            if m == 0 and G["sc_kind"][k] == "quote":   # 원문이 왼쪽부터 써지듯
                u = (t - st) / 0.9
                if u < 1:
                    blank = Image.new("RGB", size, CREAM); mask = Image.new("L", size, 0)
                    ImageDraw.Draw(mask).rectangle((0, 0, int(size[0] * ease(u)), size[1]), fill=255); base = Image.composite(base, blank, mask)
            if base.size != size: base = base.resize(size, Image.BICUBIC)
            pop = (t - st) / 0.28
            if pop < 1 and (k == 0 or sc[k - 1][1] != sc[k][1]) and G["sc_kind"][k] != "quote":
                sc_ = 0.9 + 0.1 * ease(pop); cv = Image.new("RGB", size, CREAM)
                sm = base.resize((int(size[0] * sc_), int(size[1] * sc_)), Image.BICUBIC); cv.paste(sm, ((size[0] - sm.width) // 2, (size[1] - sm.height) // 2)); return cv
            return base
        if not zoom:   # 카드: 튀어나오듯 등장
            base = im if im.size == size else im.resize(size, Image.BICUBIC)
            pop = (t - st) / 0.28
            if pop < 1 and (k == 0 or sc[k - 1][1] != sc[k][1]):
                sc_ = 0.9 + 0.1 * ease(pop); cv = Image.new("RGB", size, CREAM)
                sm = base.resize((int(size[0] * sc_), int(size[1] * sc_)), Image.BICUBIC); cv.paste(sm, ((size[0] - sm.width) // 2, (size[1] - sm.height) // 2)); return cv
            return base
        en = sc[k + 1][0] if k + 1 < len(sc) else G["total"]
        n = max(1, int((en - st) // PUNCH)); L = (en - st) / n
        def shot(j, tt):
            u = min(1, max(0, (tt - st - j * L) / max(1.0, L))); rnd = random.Random(k * 31 + j)
            if j % 3 == 2:   # 옆으로 훑기
                z = 1.14; iw, ih = im.size; cw, ch = iw / z, ih / z; dirn = 1 if (k + j) % 2 else -1
                x0 = (iw - cw) * (0.5 + 0.5 * dirn * (u - 0.5) * 1.6); x0 = min(max(0, x0), iw - cw); y0 = (ih - ch) * 0.45
                return im.resize(size, Image.BICUBIC, box=(x0, y0, x0 + cw, y0 + ch))
            if j % 2 == 0:   # 넓게: 천천히 확대·이동
                z = 1.0 + 0.07 * (u if (k + j // 2) % 2 == 0 else 1 - u); return zoomed(im, z, size, (0.5 - u) * (0.8 if k % 2 else -0.8))
            # 당겨 보기: 그림의 한 부분으로 확 들어간다
            z = 1.2 + 0.04 * u; cxr = rnd.uniform(-0.3, 0.3); cyr = rnd.uniform(-0.35, 0.1)
            iw, ih = im.size; cw, ch = iw / z, ih / z
            x0 = (iw - cw) / 2 * (1 + cxr); y0 = (ih - ch) / 2 * (1 + cyr)
            return im.resize(size, Image.BICUBIC, box=(x0, y0, x0 + cw, y0 + ch))
        j = min(n - 1, int((t - st) // L)); fr = shot(j, t)
        if j > 0 and t - st - j * L < 0.2: fr = Image.blend(shot(j - 1, st + j * L), fr, (t - st - j * L) / 0.2)
        return fr
    cur = get(idx, tm); fade = 0.45
    if idx > 0 and tm - sc[idx][0] < fade:
        prev = get(idx - 1, sc[idx][0]); u = max(0, (tm - sc[idx][0]) / fade)
        both_img = G["panels"][idx][1] not in (None, "saju") and G["panels"][idx - 1][1] not in (None, "saju")
        if both_img and idx % 2 == 1:   # 그림에서 그림으로: 번갈아 밀어내기
            q = ease(u); w_ = size[0]; off = int(w_ * q); cv = Image.new("RGB", size, "white")
            cv.paste(prev, (-off, 0)); cv.paste(cur, (w_ - off, 0)); return cv
        return Image.blend(prev, cur, u)
    return cur


def sub_overlay(i):
    c = G["cache"]
    if i in c: return c[i]
    t0, t1, who, lines = G["subs"][i]; f = G["fsub"]
    bh = 62 * len(lines) + 84; ov = Image.new("RGBA", (W, 330), (0, 0, 0, 0)); d = ImageDraw.Draw(ov); top = 40
    d.rounded_rectangle([SUBX0, top, SUBX1, top + bh], radius=30, fill=(247, 247, 250, 255), outline=COL[who], width=5)
    nm = LT.NAME[LG][who]; nw = d.textlength(nm, font=G["fname"])
    nx = SUBX0 + 36 if who == "ijeong" else SUBX1 - 36 - nw - 36
    d.rounded_rectangle([nx, top - 26, nx + nw + 36, top + 26], radius=18, fill=COL[who])
    d.text((nx + 18, top - 22), nm, font=G["fname"], fill="white"); y = top + 44
    key = G["subkey"].get(i)
    for l in lines:
        x = (SUBX0 + SUBX1) / 2 - d.textlength(l, font=f) / 2
        j = l.find(key) if key else -1
        if j >= 0:
            a_, b_ = l[:j], l[j + len(key):]
            d.text((x, y), a_, font=f, fill="black"); x += d.textlength(a_, font=f)
            d.text((x, y), key, font=f, fill=RED); x += d.textlength(key, font=f)
            d.text((x, y), b_, font=f, fill="black")
        else: d.text((x, y), l, font=f, fill="black")
        y += 62
    c.clear(); c[i] = ov; return ov


def fx_lines(size, u, seed=3):
    """집중선: 가장자리에서 가운데로 모이는 선. u는 0~1 진행."""
    w_, h_ = size; ov = Image.new("RGBA", (w_, h_), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    cx, cy = w_ / 2, h_ / 2; R0 = math.hypot(cx, cy); rnd = random.Random(seed + int(u * 6))
    a = int(200 * (1 - abs(2 * u - 1) ** 3))
    for i in range(110):
        th = rnd.uniform(0, 2 * math.pi); r1 = R0 * rnd.uniform(0.42, 0.62); wd = rnd.uniform(0.008, 0.026)
        p1 = (cx + math.cos(th) * R0 * 1.05, cy + math.sin(th) * R0 * 1.05)
        p2 = (cx + math.cos(th - wd) * R0 * 1.05, cy + math.sin(th - wd) * R0 * 1.05)
        p3 = (cx + math.cos(th - wd / 2) * r1, cy + math.sin(th - wd / 2) * r1)
        d.polygon([p1, p2, p3], fill=(40, 40, 50, a))
    return ov


def fx_shine(size, u):
    """반짝 빛줄기: 비스듬한 흰 띠가 왼쪽에서 오른쪽으로 지나간다."""
    w_, h_ = size; ov = Image.new("RGBA", (w_, h_), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    x = -0.2 * w_ + 1.6 * w_ * u; bw = w_ * 0.22
    for j in range(12):
        k = 1 - abs(j - 6) / 6; al = int(190 * k)
        xx = x + (j - 6) * bw / 12
        d.polygon([(xx, 0), (xx + bw / 12, 0), (xx + bw / 12 - h_ * 0.35, h_), (xx - h_ * 0.35, h_)], fill=(255, 255, 255, al))
    return ov


def fx_glint(u):
    """이정 선생 거울의 반짝임 (별 모양)."""
    Z = 170; ov = Image.new("RGBA", (Z * 3, Z * 3), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    r = Z * 1.3 * math.sin(math.pi * min(1, u)); c = Z * 1.5
    if r > 1:
        for ang, rr in ((0, r), (math.pi / 4, r * 0.45)):
            pts = []
            for j in range(8):
                a_ = ang + j * math.pi / 4; q = rr if j % 2 == 0 else rr * 0.14
                pts.append((c + q * math.cos(a_), c + q * math.sin(a_)))
            d.polygon(pts, fill=(255, 250, 220, 235))
        d.ellipse([c - r * 0.18, c - r * 0.18, c + r * 0.18, c + r * 0.18], fill=(255, 255, 255, 255))
    return ov.resize((Z, Z), Image.LANCZOS)


def mark_events():
    """대사마다 붙은 표시(!, spark, pop)에서 효과가 터지는 때를 뽑는다."""
    if "FXEV" in G: return G["FXEV"]
    ev = []
    for st, en, ln, a in G["seg"]:
        for who, mk in (ln.get("mark") or {}).items():
            if mk == "!": ev.append(("shake", st + 0.1)); ev.append(("lines", st + 0.1)); ev.append(("hop:" + who, st + 0.1))
            elif mk == "spark": ev.append(("shine", st + 0.15)); ev.append(("hop:" + who, st + 0.1))
            elif mk in ("?", "sweat"): ev.append(("hop:" + who, st + 0.1))
        if "pop" in ln and ln["who"] == "ijeong": ev.append(("glint", st + 0.3))
    G["FXEV"] = ev; return ev


def fx_amt(kind, tm, dur):
    for k, t0 in mark_events():
        if k == kind and t0 <= tm < t0 + dur: return (tm - t0) / dur
    return None


def spk_w(k, tm):
    """말하는 사람 가중치 0~1 (0.25초에 걸쳐 바뀜)"""
    seg = G["seg"]; i = -1
    for j, s_ in enumerate(seg):
        if s_[0] - 0.05 <= tm: i = j
        else: break
    if i < 0: return 0.5
    who = seg[i][2]["who"]; prev = seg[i - 1][2]["who"] if i > 0 else None
    tg = 1.0 if who == k else 0.0; pw = 0.5 if prev is None else (1.0 if prev == k else 0.0)
    return pw + (tg - pw) * ease((tm - seg[i][0] + 0.05) / 0.25)


_SCC = {}
def paste_sc(im, src, x, y, ax, ay, sc, al):
    """src를 (x,y)에 붙이되 기준점(ax,ay)을 중심으로 sc배, 투명도 al"""
    key = (id(src), round(sc, 3), round(al, 2))
    r = _SCC.get(key)
    if r is None:
        r = src if abs(sc - 1) < 1e-3 else src.resize((max(1, int(src.width * sc)), max(1, int(src.height * sc))), Image.LANCZOS)
        if al < 0.999:
            r = r.copy(); a = r.getchannel("A").point(lambda v: int(v * al)); r.putalpha(a)
        if len(_SCC) > 4000: _SCC.clear()
        _SCC[key] = r
    nx = ax + (x - ax) * sc; ny = ay + (y - ay) * sc
    im.paste(r, (int(round(nx)), int(round(ny))), r)


def frame(f):
    tm = f / FPS; HK = G.get("HK", 0)
    if HK and HK <= tm < HK + 0.45:
        a = frame_(f); b = hook_frame(HK - 0.01); return Image.blend(b, a, ease((tm - HK) / 0.45))
    return frame_(f)


def frame_(f):
    tm = f / FPS; rate = G["rate"]; S = G["S"]
    if tm < G["HK"]: return hook_frame(tm)
    im = G["bg"].copy()
    sa = solo_amt(tm)
    if sa > 0:
        ImageDraw.Draw(im).rectangle([PX - 4, PY - 4, PX + PW + 4, PY + PH + 4], fill="white")
        x0 = PX + (BX - PX) * sa; y0 = PY + (BY - PY) * sa; w_ = int(PW + (BW - PW) * sa); h_ = int(PH + (BH - PH) * sa)
        pim = panel_at(tm, (w_, h_)); mk = Image.new("L", (w_, h_), 0); ImageDraw.Draw(mk).rounded_rectangle([0, 0, w_ - 1, h_ - 1], radius=30, fill=255)
        im.paste(pim, (int(x0), int(y0)), mk)
    else:
        pim = panel_at(tm)
        u = fx_amt("shine", tm, 0.7)
        if u is not None: pim = pim.convert("RGBA"); pim.alpha_composite(fx_shine(pim.size, u)); pim = pim.convert("RGB")
        u = fx_amt("lines", tm, 0.6)
        if u is not None: pim = pim.convert("RGBA"); pim.alpha_composite(fx_lines(pim.size, u)); pim = pim.convert("RGB")
        sx = sy = 0; u = fx_amt("shake", tm, 0.35)
        if u is not None: amp = 12 * (1 - u); sx = int(amp * math.sin(u * 40)); sy = int(amp * 0.6 * math.cos(u * 33))
        im.paste(pim, (PX + sx, PY + sy), G["mask"])
    if sa > 0.3: ImageDraw.Draw(im).rectangle([0, H - 62, W, H], fill="white")
    # 핵심어 강조: 대사가 시작되고 0.3초 뒤 그림 위에 툭 튀어나온다
    for st_, en_, ln_, a_ in G["seg"]:
        if "pop" in ln_ and st_ + 0.3 <= tm <= en_ + G["gap"]:
            txt = ln_["pop"][LG]; fp = G.setdefault("fpop", F(SANS, 54)); dd = ImageDraw.Draw(im)
            tw = dd.textlength(txt, font=fp); bw, bh = int(tw + 70), 96
            lab = Image.new("RGBA", (bw, bh), (0, 0, 0, 0)); ld = ImageDraw.Draw(lab)
            ld.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=48, fill=(200, 30, 40, 240)); ld.text((35, 14), txt, font=fp, fill="white")
            q = ease((tm - st_ - 0.3) / 0.22); sc_ = 0.6 + 0.4 * q
            if sc_ < 1: lab = lab.resize((max(1, int(bw * sc_)), max(1, int(bh * sc_))), Image.BICUBIC)
            x1 = (PX + PW + (BX + BW - PX - PW) * sa) - 28; y1 = (PY + (BY - PY) * sa) + 28
            im.paste(lab, (int(x1 - lab.width), int(y1 + (bh - lab.height) / 2)), lab)
            break
    ch = None
    for t0, c in G["chmarks"]:
        if tm >= t0: ch = c
    if ch and ch not in ("여는 말", "미리 보기"):
        d = ImageDraw.Draw(im); tag, name = LT.CHAP[LG][ch]; fch = G["fch"]
        ls = ([tag] if tag else []) + R.wrap(d, name, fch, 330)
        bw = max(d.textlength(l, font=fch) for l in ls) + 30; bh = 38 * len(ls) + 16
        d.rounded_rectangle([34, 36, 34 + bw, 36 + bh], radius=18, fill=(245, 243, 238))
        for i, l in enumerate(ls): d.text((49, 43 + i * 38), l, font=fch, fill=RED if (tag and i == 0) else (100, 100, 108))
    cur = next((s for s in G["seg"] if s[0] - 0.05 <= tm <= s[1]), None)
    lnow = next((s for s in G["seg"] if s[0] - 0.05 <= tm <= s[1] + G["gap"]), None)
    face = lnow[2].get("face", {}) if lnow else {}; mark = lnow[2].get("mark", {}) if lnow else {}
    for k in ("ijeong", "seorin"):
        idx = 0; dy = 0
        if cur and cur[2]["who"] == k:
            i0 = int((tm - cur[0]) * rate); s = cur[3][max(0, i0):max(0, i0) + rate // FPS]
            lv = float(np.sqrt(np.mean(s ** 2))) if len(s) else 0.0
            if lv > 0.02 and (f // 3) % 2 == 0: idx = 1
            dy = int(-7 * abs(math.sin(tm * 6)))
            hop = (tm - cur[0]) / 0.25
            if 0 <= hop < 1: dy -= int(12 * math.sin(math.pi * hop))      # 말을 시작할 때 한 번 들썩
        else:
            dy = int(3 * math.sin(tm * 1.7 + (0 if k == "ijeong" else 2)))   # 듣는 사람은 숨 쉬듯 살짝
        u = fx_amt("hop:" + k, tm, 0.35)
        if u is not None: dy -= int(22 * math.sin(math.pi * u))
        if f in G["blinks"][k]: idx = 2      # 감은 눈은 끊기지 않게 한 번에
        x, y = G["pos"][k]
        if k == "seorin" and sa > 0: x = int(x + (W - x + 30) * sa)        # 크게 보기 동안 서린은 오른쪽으로 빠진다
        if x < W:
            fc = G["FACE"][k].get(face.get(k))
            if fc and cur and cur[2]["who"] == k and tm - cur[0] > 1.0: fc = None   # 말하는 사람은 첫 1초만 표정, 그다음은 입이 움직이는 그림
            w8 = spk_w(k, tm); scl = 0.95 + 0.09 * w8; alp = 0.68 + 0.32 * w8   # 말하는 사람은 조금 크게, 듣는 사람은 작고 옅게
            bw_, bh_ = S[k][0].size; axx = x + bw_ / 2; ayy = y + dy + bh_
            if fc: paste_sc(im, fc[0], x + fc[1], y + dy + fc[2], axx, ayy, scl, alp)
            else: paste_sc(im, S[k][idx], x, y + dy, axx, ayy, scl, alp)
            if k == "ijeong":
                u = fx_amt("glint", tm, 0.8)
                if u is not None:
                    gl = fx_glint(u); w_, h_ = S[k][0].size
                    im.paste(gl, (x + int(w_ * 0.76) - 85, y + dy + int(h_ * 0.56) - 85), gl)
            if k in mark and lnow and tm >= lnow[0] + 0.1 and tm <= lnow[0] + 2.2:
                mi = mark_img(mark[k]); q = (tm - lnow[0] - 0.1) / 0.2; sc_ = 1.0 if q >= 1 else 0.3 + 0.9 * math.sin(q * math.pi * 0.6) / math.sin(math.pi * 0.6) * q
                sc_ = max(0.3, min(1.15, sc_)); mm = mi.resize((max(1, int(150 * sc_)), max(1, int(150 * sc_))), Image.LANCZOS)
                w_, h_ = S[k][0].size; ax = x + int(w_ * (0.84 if k == "seorin" else 0.86)); ay = y + int(h_ * 0.04) + dy + int(4 * math.sin(tm * 8))
                im.paste(mm, (ax - mm.width // 2, ay - mm.height // 2), mm)
    for i, sb in enumerate(G["subs"]):
        if sb[0] - 0.05 <= tm < sb[1]:
            ov = sub_overlay(i)
            bx_, by_ = BX + BW // 2 - (SUBX0 + SUBX1) // 2, BY + BH + 12 - 40   # 크게 보기: 그림 아래로, 그림과 함께 미끄러지듯 옮긴다
            im.paste(ov, (int(bx_ * sa), int(SUBTOP - 40 + (by_ - SUBTOP + 40) * sa)), ov)
            break
    return chapter_overlay(im, tm)


def render_range(args):
    f0, f1, out = args; init_draw()  # LG는 fork로 이어받음
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                           "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
    for f in range(f0, f1): ff.stdin.write(frame(f).tobytes())
    ff.stdin.close(); ff.wait(); return out


def main(script, voice_dir, sprite_dir, out, dirs, gap="0.35", mode="full", lang="ko"):
    prepare(script, voice_dir, sprite_dir, dirs.split(","), float(gap), lang)
    total = G["total"]; nfr = int(total * FPS)
    print("길이", round(total, 1), "초 =", f"{int(total//60)}:{int(total%60):02d}", "화면", len(G["scenes"]), "크게보기", [(round(a), round(b)) for a, b in G["solo"]])
    for t0, c in G["chmarks"]: print(f"{int(t0//60)}:{int(t0%60):02d} {LT.CHAP[LG][c][1]}")
    if mode == "info": return
    if mode.startswith("stills:"):
        init_draw(); os.makedirs(out, exist_ok=True)
        for t in mode[7:].split(","): frame(int(float(t) * FPS)).save(os.path.join(out, f"t{t}.jpg"), quality=85)
        return
    if mode.startswith("range:"):
        a, b = [float(x) for x in mode[6:].split(",")]; f0, f1 = int(a * FPS), int(b * FPS)
        vid = render_range((f0, f1, out + ".v.mp4"))
        wav_out = out + ".wav"
        with wave.open(wav_out, "w") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(G["rate"]); w.writeframes((np.clip(G["audio"], -1, 1) * 32767).astype(np.int16).tobytes())
        bb, sr = bed(total, G["ev"]); bed_out = out + ".bed.wav"
        with wave.open(bed_out, "w") as w:
            w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr); w.writeframes((np.clip(bb, -1, 1) * 32767).astype(np.int16).tobytes())
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", vid, "-ss", str(a), "-i", wav_out, "-ss", str(a), "-i", bed_out,
                        "-filter_complex", "[1:a]aresample=48000,pan=stereo|c0=c0|c1=c0[v];[v][2:a]amix=inputs=2:duration=first:normalize=0[a]",
                        "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", out], check=True)
        for p_ in (vid, wav_out, bed_out): os.remove(p_)
        print("done", out); return
    wav_out = out + ".wav"
    with wave.open(wav_out, "w") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(G["rate"])
        w.writeframes((np.clip(G["audio"], -1, 1) * 32767).astype(np.int16).tobytes())
    n = os.cpu_count() or 2; n = max(1, min(n, 8)); step = math.ceil(nfr / n)
    jobs = [(i * step, min(nfr, (i + 1) * step), f"{out}.part{i}.mp4") for i in range(n) if i * step < nfr]
    with Pool(len(jobs)) as p: parts = p.map(render_range, jobs)
    lst = out + ".txt"; open(lst, "w").write("".join(f"file '{p}'\n" for p in parts))
    extra = []
    if os.environ.get("BGM") or os.environ.get("SFX"):
        b, sr = bed(total, G["ev"]); bed_out = out + ".bed.wav"
        with wave.open(bed_out, "w") as w:
            w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr); w.writeframes((np.clip(b, -1, 1) * 32767).astype(np.int16).tobytes())
        extra = [bed_out]
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-i", wav_out, "-i", bed_out,
                        "-filter_complex", "[1:a]aresample=48000,pan=stereo|c0=c0|c1=c0[v];[v][2:a]amix=inputs=2:duration=first:normalize=0[a]",
                        "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", out], check=True)
    else:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-i", wav_out, "-c:v", "copy",
                        "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", out], check=True)
    for p in parts + [lst, wav_out] + extra: os.remove(p)
    print("done", out)


if __name__ == "__main__":
    main(*sys.argv[1:])
