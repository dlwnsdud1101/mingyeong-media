"""命鏡 대화형 쇼츠 렌더러 2판 (1080x1920, 30fps).
1판과 다른 점: 자막을 토막 내어 말에 맞춰 띄움(핵심어 빨강) · 표정 바꾸기 · 한 대사 안에서도 화면 전환 ·
그림 확대 이동을 크게 · 카드는 튀어나오듯 등장 · 말 속도 · 배경음과 효과음.
대사에 쓸 수 있는 키: img(이름 또는 이름 목록) · face(말하는 사람 표정) · react(듣는 사람 표정) · hl(빨갛게 할 낱말, 언어별)
사용: SPEED=1.18 BGM=.. SFX=.. python3 -I render2.py script.json lang voice_dir sprite_dir expr_dir out.mp4 img_dir"""
import json, sys, math, random, subprocess, wave, os, re
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import render as R1
from render import W, H, FPS, FONT, FONT_IDX, COL, PANEL, load_wav, load_panel, wrap
import os as _os
_NOTO = _os.environ.get("MG_NOTO_DIR", "/usr/share/fonts/opentype/noto/")   # 글꼴 폴더(윈도우면 바꿔 지정)
_FD = _os.environ.get("MG_FONT_DIR", "/home/claude/fonts/")

GAP = 0.16
SPACED = {"ko", "en", "es", "vi"}
THFONT = (_FD + "Prompt-600.ttf")
SPEED = float(os.environ.get("SPEED", "1"))
RED = (200, 30, 40)
SIDE = {"ijeong": "left", "seorin": "right"}
# 표정 균형: 눈 감은 얼굴은 짧게, 듣는 사람 반응도 짧게. 그 뒤에는 눈 뜬 기본 얼굴로 돌아간다.
CLOSED = {"ijeong": {"smile", "awkward"}, "seorin": {"smile"}}
FALLBACK = {"ijeong": "explain", "seorin": None}
BASEFACE = set(os.environ.get("BASEFACE", "explain").split(","))
DEFACE = {"ijeong": os.environ.get("DEFACE_IJEONG", ""), "seorin": os.environ.get("DEFACE_SEORIN", "")}
CLOSED_HOLD = float(os.environ.get("CLOSED_HOLD", 1.4)); REACT_HOLD = float(os.environ.get("REACT_HOLD", 1.8))


def tempo(a, rate, f):
    p = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "f32le", "-ar", str(rate), "-ac", "1", "-i", "-", "-af", f"atempo={f}",
                        "-f", "f32le", "-ar", str(rate), "-ac", "1", "-"], input=a.astype(np.float32).tobytes(), capture_output=True, check=True)
    return np.frombuffer(p.stdout, dtype=np.float32).copy()


_JB = None
def breaks(text, lang):
    """줄을 끊어도 되는 자리(글자 번호)와 그 자리의 좋음 정도(작을수록 좋음)."""
    n = len(text); out = {}; kana = lambda c: "\u3040" <= c <= "\u309f"
    for i in range(1, n):
        a_, b_ = text[i - 1], text[i]
        if b_ in "、。，！？」』）》…・": continue
        if lang == "ja" and a_ in "おご" and not kana(b_) and b_ not in "、。！？「」": continue   # お金・ご飯은 가르지 않음
        if lang == "ja" and b_ in "おご" and i + 1 < n and not kana(text[i + 1]) and text[i + 1] not in "、。！？「」": out.setdefault(i, 1); continue
        if a_ in "、，。！？：；": out[i] = 0
        elif lang == "ja" and a_ in "はがをにでともへ" and not kana(b_): out.setdefault(i, 1)
        elif lang == "ja" and kana(a_) and not kana(b_): out.setdefault(i, 2)
    if lang == "th":
        global _TH
        try: _TH
        except NameError:
            from thtok import tok as _TH
        i = 0
        for w_ in _TH(text):
            i += len(w_)
            if 0 < i < n: out[i] = 0 if text[i - 1] == " " else 2
    if lang.startswith("zh"):
        global _JB
        if _JB is None:
            import jieba, logging; jieba.setLogLevel(logging.ERROR); _JB = jieba
        i = 0
        for w_ in _JB.cut(text):
            i += len(w_)
            if 0 < i < n and text[i] not in "、。，！？」』）》…・": out.setdefault(i, 2)
    return out


def wrapL(dr, text, font, maxw, lang):
    ls = _wrapL(dr, text, font, maxw, lang)
    for i in range(len(ls) - 1):   # 命鏡은 두 줄로 나누지 않는다
        if ls[i].endswith("命") and ls[i + 1].startswith("鏡"): ls[i] = ls[i][:-1].rstrip(); ls[i + 1] = "命" + ls[i + 1]
    return ls


def _wrapL(dr, text, font, maxw, lang):
    ls = __wrapL(dr, text, font, maxw, lang)
    if lang not in SPACED and len(ls) >= 2:   # 끝 한두 글자만 아랫줄에 남지 않게
        while len(ls[-1]) <= 2 and len(ls[-2]) > 4 and dr.textlength(ls[-2][-1] + ls[-1], font=font) <= maxw and ls[-2][-1] not in "「『（":
            ls[-1] = ls[-2][-1] + ls[-1]; ls[-2] = ls[-2][:-1]
    return ls


def __wrapL(dr, text, font, maxw, lang):
    """줄바꿈. 한국어는 띄어쓰기, 일본어·중국어는 문장부호·조사·낱말 경계에서만 끊는다."""
    if lang == "ko":   # 두 줄이면 뜻이 끊기는 자리(쉼표, ~는/면/고 뒤)에서 고르게, '~의' 뒤는 피한다
        L = lambda t: dr.textlength(t, font=font)
        if L(text) <= maxw: return [text]
        cand = []
        for m in re.finditer(r"\s+", text):
            a, b = text[:m.start()], text[m.end():]
            if L(a) <= maxw and L(b) <= maxw:
                nb = b.split(" ")[0]
                pen = abs(L(a) - L(b)) / 3 + (400 if a.endswith("의") else 0) + (400 if nb in ("건", "것", "거", "게", "수", "줄", "뿐", "데", "적", "때", "만큼", "것이", "건데") or nb.startswith(("건 ", "것", "수 ")) else 0) \
                      - (260 if a[-1] in ",." else 170 if a[-1] in "는은면고서이가을를에" else 0)
                cand.append((pen, a, b))
        if cand: _, a, b = min(cand); return [a, b]
    if lang in SPACED: return wrap(dr, text, font, maxw)
    L = lambda t: dr.textlength(t, font=font)
    if L(text) <= maxw: return [text]
    br = breaks(text, lang)
    ok = [i for i in br if L(text[:i]) <= maxw and L(text[i:]) <= maxw]
    if ok:   # 두 줄로 되면 길이가 고르고 좋은 자리에서
        i = min(ok, key=lambda k: abs(L(text[:k]) - L(text[k:])) + br[k] * 130); return [text[:i], text[i:]]
    lines, rest = [], text
    while L(rest) > maxw:
        b_ = breaks(rest, lang); c = [i for i in b_ if L(rest[:i]) <= maxw]
        i = max(c) if c else max(k for k in range(1, len(rest)) if L(rest[:k]) <= maxw)
        lines.append(rest[:i]); rest = rest[i:]
    lines.append(rest); return lines


def chunks(dr, text, font, maxw, lang):
    """자막 토막: 한 번에 두 줄까지만. 문장 → 쉼표 → 줄 단위 순으로 나눈다."""
    def nlines(t): return len(wrapL(dr, t, font, maxw, lang))
    sents = [s.strip() for s in re.findall(r"[^.?!。？！]+[.?!。？！]*[\"”」』）)]*", text) if s.strip()]
    _m = []
    for x in sents:   # 인용 뒤에 이어지는 말(って·と·，·싶어서 등)은 앞 문장에 붙인다
        if _m and (x[0] in "，、,'’" or (lang == "ja" and re.match(r"(って|と[^\u3040-\u309f]|と、|という)", x)) or (lang == "ko" and _m[-1].endswith(("?'", "?\"")) and x[:1] not in "\"'")):
            sp = " " if lang in SPACED and x[0] not in "，、,'’" else ""
            _m[-1] = _m[-1] + sp + x
        else: _m.append(x)
    sents = _m
    out = []
    for s in sents:
        if nlines(s) <= 2: out.append(s); continue
        parts = [p for p in re.findall(r"[^,，、]+[,，、]?\s*" if lang != "th" else r"\S+\s*", s) if p.strip()]
        _q = []
        for p in parts:   # 따옴표 안의 쉼표에서는 나누지 않는다
            if _q and (sum(_q[-1].count(o) for o in "「『“") > sum(_q[-1].count(o) for o in "」』”") or _q[-1].count('"') % 2 == 1): _q[-1] += p
            else: _q.append(p)
        parts = _q
        grp, cur = [], []
        for p in parts:
            if cur and nlines("".join(cur) + p) > 2: grp.append(cur); cur = [p]
            else: cur.append(p)
        if cur: grp.append(cur)
        # 마지막 토막이 너무 짧으면 앞 토막에서 한 마디를 넘겨받는다
        while len(grp) >= 2 and len(grp[-2]) >= 2 and len("".join(grp[-1])) * 2 < len("".join(grp[-2])) \
                and nlines(grp[-2][-1] + "".join(grp[-1])) <= 2:
            grp[-1].insert(0, grp[-2].pop())
        out += ["".join(g).strip() for g in grp]
    def even(c, depth=0):   # 두 줄이 넘으면 낱말 경계에서 고르게 나누고, 나눈 조각도 다시 살핀다
        ls = wrapL(dr, c, font, maxw, lang)
        if len(ls) <= 2 or depth > 4: return [c]
        k = math.ceil(len(ls) / 2); rest = c; pcs = []
        for part in range(k, 1, -1):
            tgt = len(rest) / part
            cand = [m.end() for m in re.finditer(r"\s+", rest)] if lang in SPACED else list(breaks(rest, lang))
            cand = [i for i in cand if 0 < i < len(rest)] or [int(tgt)]
            inq = lambda x: sum(rest[:x].count(o) for o in "「『“") > sum(rest[:x].count(o) for o in "」』”") or rest[:x].count('"') % 2 == 1
            i = min(cand, key=lambda x: abs(x - tgt) + (8 if rest[:x].rstrip().endswith("의") else 0) - (4 if rest[:x].rstrip()[-1:] in "는은면고,，、" else 0) + (40 if inq(x) else 0)); pcs.append(rest[:i].strip()); rest = rest[i:]
        pcs.append(rest.strip())
        return [y for p in pcs for y in even(p, depth + 1)]
    final = [y for c in out for y in even(c)]
    # 너무 짧은 토막은 앞 토막에 붙인다(두 줄을 넘지 않을 때)
    merged = []
    for c in final:
        J = " " if lang in SPACED or lang == "th" else ""
        if merged and len(c) <= 6 and nlines(merged[-1] + J + c) <= 2:
            merged[-1] += J + c
        else: merged.append(c)
    k = 0   # 앞에 못 붙은 짧은 토막은 뒤 토막 앞에 붙인다
    while k < len(merged) - 1:
        J = " " if lang in SPACED or lang == "th" else ""
        if len(merged[k]) <= 6 and nlines(merged[k] + J + merged[k + 1]) <= 2:
            merged[k:k + 2] = [merged[k] + J + merged[k + 1]]
        else: k += 1
    return merged


def draw_hl(dr, x, y, text, font, keys):
    """핵심어만 빨갛게 그린다."""
    spans = []
    for k in keys:
        for m in re.finditer(re.escape(k), text): spans.append((m.start(), m.end()))
    spans.sort(); pos = 0
    for s, e in spans:
        if s < pos: continue
        if s > pos: dr.text((x, y), text[pos:s], font=font, fill="black"); x += dr.textlength(text[pos:s], font=font)
        dr.text((x, y), text[s:e], font=font, fill=RED); x += dr.textlength(text[s:e], font=font); pos = e
    if pos < len(text): dr.text((x, y), text[pos:], font=font, fill="black")


def bed(total, marks):
    def load(path):
        p = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", path, "-f", "f32le", "-ar", "48000", "-ac", "2", "-"], capture_output=True, check=True)
        return np.frombuffer(p.stdout, dtype=np.float32).reshape(-1, 2).copy()
    sr = 48000; n = int(total * sr); out = np.zeros((n, 2), np.float32)
    bgm = os.environ.get("BGM")
    if bgm:
        m = load(bgm); x = int(3.0 * sr); g = 10 ** (float(os.environ.get("BGM_DB", "-21")) / 20); pos = 0; first = True
        fi = np.sin(np.linspace(0, np.pi / 2, x))[:, None]; fo = np.cos(np.linspace(0, np.pi / 2, x))[:, None]
        while pos < n:
            c = m.copy()
            if not first: c[:x] *= fi
            c[-x:] *= fo
            k = min(len(c), n - pos); out[pos:pos + k] += c[:k] * g; pos += len(c) - x; first = False
        a = int(0.9 * sr); out[:a] *= (np.linspace(0, 1, a) ** 2)[:, None]
        z = int(1.5 * sr); out[-z:] *= np.linspace(1, 0, z)[:, None]
    # 효과음: 종류별 파일. marks = [(시간, 종류)], 종류는 hook · card · item · end
    kinds = {"hook": ("SFX_HOOK", -1), "card": ("SFX_CARD", -4), "item": ("SFX_ITEM", -6), "end": ("SFX_END", -20), "aha": ("SFX_AHA", -9)}
    cache = {}
    for t, kind in marks:
        envn, db = kinds[kind]; path = os.environ.get(envn) or (os.environ.get("SFX_CARD") if kind in ("hook", "item") else None)
        if not path: continue
        if path not in cache: cache[path] = load(path)
        e = cache[path] * 10 ** ((db + float(os.environ.get("SFX_DB", "0"))) / 20); p0 = int(t * sr); k = min(len(e), n - p0)
        if k > 0: out[p0:p0 + k] += e[:k]
    return out, sr


ZM = 1.1   # 그림 확대 여유(클로즈업 줄임)
def is_card(name): return bool(name) and (name == "end" or name.startswith(("Q", "HOOK", "B", "M", "N", "chart:")))


def main(script, lang, voice_dir, sprite_dir, expr_dir, out, img_dir=None):
    sc = json.load(open(script, encoding="utf-8")); rate = 24000; clips = []
    for i, ln in enumerate(sc["lines"]):
        a, rate = load_wav(os.path.join(voice_dir, f"{i+1:02d}.wav"))
        k = np.where(np.abs(a) > 0.01)[0]
        if len(k): a = a[max(0, k[0] - int(rate * 0.03)):k[-1] + int(rate * 0.10)]
        sp = float(os.environ.get("SPEED_" + ln["who"].upper(), SPEED))   # 캐릭터별 속도가 있으면 그것을 쓴다
        if sp != 1.0: a = tempo(a, rate, sp)
        fr = int(rate * 0.02)
        env = np.array([np.sqrt((a[j:j + fr] ** 2).mean()) for j in range(0, len(a) - fr, fr)]); act = env[env > 0.02]
        if len(act):
            g = min(0.11 / np.sqrt((act ** 2).mean()), 0.95 / max(np.abs(a).max(), 1e-6)); a = (a * g).astype(np.float32)
        clips.append((ln, a))
    LEAD = 0.5   # 시작 소리와 제목 카드가 먼저 나오고 말이 시작된다
    t, seg, audio = LEAD, [], [np.zeros(int(LEAD * rate), np.float32)]
    for ln, a in clips:
        d = len(a) / rate; seg.append((t, t + d, ln, a)); audio += [a, np.zeros(int(GAP * rate), np.float32)]; t += d + GAP
    total = t + 0.9; audio.append(np.zeros(int(0.9 * rate), np.float32)); allaudio = np.concatenate(audio)

    fi = FONT_IDX.get(lang, 0)
    TF = (lambda sz: ImageFont.truetype(THFONT, sz)) if lang == "th" else (lambda sz: ImageFont.truetype(FONT, sz, index=fi))
    f_title = TF(80); f_sub = TF(62)
    f_name = TF(40); f_foot = ImageFont.truetype(FONT, 34, index=fi)
    tmp = ImageDraw.Draw(Image.new("RGB", (10, 10)))

    # 자막 토막과 시간
    subs = []   # (t0, t1, who, [줄], keys)
    for (t0, t1, ln, a) in seg:
        cs = chunks(tmp, ln[lang], f_sub, 880, lang); wts = [len(re.sub(r"\s", "", c)) + 2 for c in cs]; acc = t0
        keys = (ln.get("hl") or {}).get(lang, [])
        for c, w_ in zip(cs, wts):
            d = (t1 - t0) * w_ / sum(wts); subs.append((acc, acc + d, ln["who"], wrapL(tmp, c, f_sub, 880, lang), keys)); acc += d

    # 화면(샷): 대사마다 그림 1장 이상. 한 장이 길면 구도를 바꿔 둘로 나눈다.
    shots = []  # (t0, t1, name, kind)
    WIDE = set()
    for k, (t0, t1, ln, a) in enumerate(seg):
        end = seg[k + 1][0] if k + 1 < len(seg) else total
        imgs = ln.get("img"); imgs = imgs if isinstance(imgs, list) else [imgs]
        if ln.get("wide"): WIDE.update(i for i in imgs if is_card(i))   # 카드만 통째로(그림은 움직인다)
        if k == 0 and imgs == ["HOOK"] and end - t0 > 3.0:   # 첫 카드는 2초만, 이어서 첫 그림을 미리 보여 준다
            first = next((i for l2 in sc["lines"] for i in (l2["img"] if isinstance(l2["img"], list) else [l2["img"]]) if not is_card(i)), None)
            if first:
                shots.append((t0, t0 + 2.0, "HOOK")); shots.append((t0 + 2.0, end, first)); continue
        if False: WIDE.update(imgs)   # 통째로 보여야 하는 그림(좌우 대비 등): 자르지 않고 거의 움직이지 않음
        n = len(imgs)
        for j, nm in enumerate(imgs):
            shots.append((t0 + (end - t0) * j / n, t0 + (end - t0) * (j + 1) / n, nm))
    shots[0] = (0.0, shots[0][1], shots[0][2])   # 첫 화면은 영상 맨 처음부터
    _sh = []   # 같은 그림이 이어지면 한 샷으로 합쳐 한 방향으로만 천천히 움직인다(대사마다 되돌아가며 흔들리지 않게)
    for s_ in shots:
        if _sh and _sh[-1][2] == s_[2] and not is_card(s_[2]): _sh[-1] = (_sh[-1][0], s_[1], s_[2])
        else: _sh.append(s_)
    shots = _sh
    names = sorted({s[2] for s in shots})
    pw, ph = PANEL[2] - PANEL[0], PANEL[3] - PANEL[1]
    def big(nm):
        """그림은 확대 이동할 여유를 두고 크게 읽는다."""
        p = os.path.join(img_dir, nm + ".png") if nm and img_dir else None
        rp = os.path.join(img_dir, nm + ".raw.png") if nm and img_dir else None
        if rp and os.path.exists(rp):   # 이미 패널 크기로 만든 카드(옛 영상에서 뽑은 것): 그대로 쓴다
            return Image.open(rp).convert("RGB").resize((pw, ph), Image.LANCZOS)
        if nm in WIDE and p and os.path.exists(p):   # 그림 전체가 들어가게 맞추고 남는 곳은 바탕색
            im = Image.open(p).convert("RGB"); r = min(pw / im.width, ph / im.height)
            im = im.resize((int(im.width * r), int(im.height * r)), Image.LANCZOS)
            cv = Image.new("RGB", (pw, ph), (252, 250, 246)); cv.paste(im, ((pw - im.width) // 2, (ph - im.height) // 2)); return cv
        if not is_card(nm) and p and os.path.exists(p):
            im = Image.open(p).convert("RGB"); r = max(pw / im.width, ph / im.height) * ZM
            im = im.resize((int(im.width * r) + 1, int(im.height * r) + 1), Image.LANCZOS)
            x0, y0 = (im.width - int(pw * ZM)) // 2, (im.height - int(ph * ZM)) // 2
            return im.crop((x0, y0, x0 + int(pw * ZM), y0 + int(ph * ZM)))
        if is_card(nm) and p and os.path.exists(p):   # 글 카드는 자르지 않고 통째로
            im = Image.open(p).convert("RGB"); bgp = im.getpixel((2, 2))
            from PIL import ImageChops
            bb = ImageChops.difference(im, Image.new("RGB", im.size, bgp)).convert("L").point(lambda v: 255 if v > 18 else 0).getbbox()
            if bb:   # 여백을 잘라 글씨를 크게
                m_ = 40; im = im.crop((max(0, bb[0] - m_), max(0, bb[1] - m_), min(im.width, bb[2] + m_), min(im.height, bb[3] + m_)))
            r = min(pw * 0.94 / im.width, ph * 0.92 / im.height)
            im = im.resize((int(im.width * r), int(im.height * r)), Image.LANCZOS)
            cv = Image.new("RGB", (pw, ph), bgp); cv.paste(im, ((pw - im.width) // 2, (ph - im.height) // 2)); return cv
        return load_panel(nm, img_dir, FONT)
    if os.environ.get("SHOTS_ONLY"):
        json.dump([list(x) for x in shots], open(os.environ["SHOTS_ONLY"], "w")); return
    P = {nm: big(nm) for nm in names}
    mask = Image.new("L", (pw, ph), 0); ImageDraw.Draw(mask).rounded_rectangle([0, 0, pw - 1, ph - 1], radius=36, fill=255)
    random.seed(11)
    moves = []
    for i, (t0, t1, nm) in enumerate(shots):   # 샷마다 확대/축소와 이동 방향을 번갈아
        zin = i % 2 == 0; sc_ = min(1.0, (t1 - t0) / 6.0)   # 짧은 컷은 덜 움직여 속도를 고르게
        dx = random.choice((-1, 1)) * 0.012 * sc_; dy = random.choice((-1, 0, 1)) * 0.008 * sc_; zz = 1 + 0.03 * sc_
        moves.append((1.00, zz, -dx, dx, -dy, dy) if zin else (zz, 1.00, dx, -dx, dy, -dy))
    ease = lambda x: 1 - (1 - x) ** 3

    def frame_of(i, tm):
        t0, t1, nm = shots[i]; im = P[nm]; u = min(1, max(0, (tm - t0) / max(0.3, t1 - t0)))
        if is_card(nm) or nm in WIDE:
            z = 1.0 + (0.012 if nm in WIDE else 0.015) * u; cw, ch = pw / z, ph / z; x0, y0 = (pw - cw) / 2, (ph - ch) / 2
            fr = im.resize((pw, ph), Image.BICUBIC, box=(x0, y0, x0 + cw, y0 + ch))
            pop = (tm - t0) / 0.22
            if pop < 1 and nm not in WIDE and (i == 0 or shots[i - 1][2] != nm):   # 튀어나오듯 등장
                s = 0.86 + 0.14 * ease(max(0, pop)); bgc = Image.new("RGB", (pw, ph), (252, 250, 246))
                sm = fr.resize((int(pw * s), int(ph * s)), Image.BICUBIC); bgc.paste(sm, ((pw - sm.width) // 2, (ph - sm.height) // 2)); fr = bgc
            return fr
        z0, z1, ax, bx, ay, by = moves[i]; z = z0 + (z1 - z0) * u; cx = 0.5 + ax + (bx - ax) * u; cy = 0.5 + ay + (by - ay) * u
        bw, bh = im.width, im.height; cw, ch = bw / ZM / z, bh / ZM / z
        x0 = min(max(0, cx * bw - cw / 2), bw - cw); y0 = min(max(0, cy * bh - ch / 2), bh - ch)
        return im.resize((pw, ph), Image.BICUBIC, box=(x0, y0, x0 + cw, y0 + ch))

    def panel_at(tm):
        i = max(k for k, s in enumerate(shots) if tm >= s[0] - 1e-6) if tm >= shots[0][0] else 0
        cur = frame_of(i, max(tm, shots[i][0]))
        if i > 0 and not is_card(shots[i][2]) and shots[i - 1][2] != shots[i][2] and tm - shots[i][0] < 0.24:
            e = tm - shots[i][0]
            if True:   # 그림 → 그림도 겹치면 두 장면이 반투명으로 겹쳐 보여서 바탕색을 거친다: 겹치지 않게 바탕색을 거쳐서
                pl = Image.new("RGB", (pw, ph), (252, 250, 246))
                return Image.blend(frame_of(i - 1, shots[i][0]), pl, e / 0.12) if e < 0.12 else Image.blend(pl, cur, (e - 0.12) / 0.12)
            if e < 0.18: return Image.blend(frame_of(i - 1, shots[i][0]), cur, e / 0.18)
        return cur

    # 캐릭터: 기본 세 장 + 표정(다문 입 a, 벌린 입 b)
    def sprites(name, hgt=610):
        files = {}
        for f in sorted(os.listdir(sprite_dir)):
            if f.startswith(name):
                key = "neutral" if "neutral" in f else "talking" if "talking" in f else "blink"; files[key] = os.path.join(sprite_dir, f)
        if expr_dir and os.path.isdir(expr_dir):
            for f in sorted(os.listdir(expr_dir)):
                m = re.match(rf"{name}-{SIDE[name]}-([a-z]+)-([ab])\.png$", f)
                if m: files[f"{m.group(1)}-{m.group(2)}"] = os.path.join(expr_dir, f)
        ims = {k: Image.open(p).convert("RGBA") for k, p in files.items()}
        bb = [im.getchannel("A").point(lambda v: 255 if v > 10 else 0).getbbox() for im in ims.values()]
        box = (min(b[0] for b in bb), min(b[1] for b in bb), max(b[2] for b in bb), max(b[3] for b in bb))
        out_ = {}
        for k, im in ims.items():
            c = im.crop(box); s_ = hgt / c.height; out_[k] = c.resize((int(c.width * s_), hgt), Image.LANCZOS)
        return out_
    S = {k: sprites(k) for k in ("ijeong", "seorin")}
    BOT = 1845
    pos = {"ijeong": (30, BOT - S["ijeong"]["neutral"].height), "seorin": (W - 30 - S["seorin"]["neutral"].width, BOT - S["seorin"]["neutral"].height)}
    def face(k, name, mouth_open, blink):
        if k == "ijeong" and name in BASEFACE: name = None   # 기본 설명 얼굴은 기본 그림(가만히·말하기·깜빡임)으로: 듣다가 말할 때 얼굴이 튀지 않게
        if not (name and f"{name}-a" in S[k]) and DEFACE[k] and f"{DEFACE[k]}-a" in S[k]: name = DEFACE[k]   # 기본 그림 묶음은 표정 묶음과 얼굴 위치가 달라 바뀔 때 튄다: 표정 묶음 안에서만 바꾼다
        if name and f"{name}-a" in S[k]: return S[k][f"{name}-b" if mouth_open else f"{name}-a"]
        return S[k]["talking"] if mouth_open else S[k]["blink"] if blink else S[k]["neutral"]

    bg = Image.new("RGB", (W, H), "white"); d = ImageDraw.Draw(bg); ty = 80
    _tls = sc["title"][lang].split("\n")
    while max(d.textlength(t, font=f_title) for t in _tls) > W - 90 and f_title.size > 50:
        f_title = TF(f_title.size - 2)
    for tl in _tls:
        tw = d.textlength(tl, font=f_title); d.text(((W - tw) / 2, ty), tl, font=f_title, fill="black"); ty += 102
    d.rectangle([(W - 520) / 2, ty + 14, (W + 520) / 2, ty + 21], fill=RED)
    foot = "命鏡  myeonggyeong.com"; d.text(((W - d.textlength(foot, font=f_foot)) / 2, H - 62), foot, font=f_foot, fill=(110, 110, 110))

    def level(a, i0):
        s = a[i0:i0 + rate // FPS]; return float(np.sqrt(np.mean(s ** 2))) if len(s) else 0.0
    random.seed(7); blinks = {k: set() for k in S}
    for k in S:
        tt = random.uniform(1, 3)
        while tt < total:
            for j in range(4): blinks[k].add(int(tt * FPS) + j)
            tt += random.uniform(2.5, 4.5)

    # 소리: 낭독 + 배경음 + 효과음(카드가 처음 뜰 때)
    wav_out = out + ".wav"
    with wave.open(wav_out, "w") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes((np.clip(allaudio, -1, 1) * 32767).astype(np.int16).tobytes())
    marks = []
    for i, s_ in enumerate(shots):
        nm = s_[2]
        if not is_card(nm) or (i > 0 and shots[i - 1][2] == nm): continue
        prev = shots[i - 1][2] if i > 0 else ""
        kind = "end" if nm == "end" else "hook" if nm.startswith("HOOK") else \
               "item" if is_card(prev) and prev[:1] == nm[:1] and prev != "end" else "card"   # 같은 카드에 항목이 더해질 때는 item
        marks.append((s_[0], kind))
    # 놀라거나 깨닫는 대사가 시작될 때는 깨달음 소리. 같은 순간의 카드 소리는 뺀다.
    if os.environ.get("SFX_AHA"):
        for (t0, t1, ln, a_) in seg:
            if ln.get("face") == "surprised" or ln.get("aha"):
                marks = [m for m in marks if abs(m[0] - t0) > 0.2 or m[1] in ("hook", "end")] + [(t0, "aha")]
    b, sr = bed(total, marks); bed_out = out + ".bed.wav"
    with wave.open(bed_out, "w") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr); w.writeframes((np.clip(b, -1, 1) * 32767).astype(np.int16).tobytes())

    nfr = int(total * FPS)
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                           "-i", wav_out, "-i", bed_out, "-filter_complex",
                           "[1:a]aresample=48000,pan=stereo|c0=c0|c1=c0[v];[v][2:a]amix=inputs=2:duration=first:normalize=0,volume=3.5dB,alimiter=limit=0.97[a]",
                           "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                           "-c:a", "aac", "-b:a", "192k", "-shortest", out], stdin=subprocess.PIPE)
    PREV = {k: ("base", None, None, -99) for k in ("ijeong", "seorin")}; prev_who = None; who_t = -9
    for f in range(nfr):
        tm = f / FPS
        ki = next((k for k, s in enumerate(seg) if s[0] - 0.03 <= tm <= s[1] + GAP), None); cur = seg[ki] if ki is not None else None
        im = bg.copy(); dr = ImageDraw.Draw(im); im.paste(panel_at(tm), (PANEL[0], PANEL[1]), mask)
        if shots[-1][2] == "end" and tm >= shots[-1][0]: dr.rectangle([0, H - 75, W, H], fill="white")   # 끝 카드와 겹치는 아래 주소는 뺀다
        who = cur[2]["who"] if cur else None
        for k in ("ijeong", "seorin"):
            op = False; dy = 0; nm = None
            if cur:
                nm = cur[2].get("face") if who == k else cur[2].get("react")
                el = tm - cur[0]
                if who != k and el > REACT_HOLD: nm = None                      # 듣는 사람 표정은 잠깐만
                if nm in CLOSED[k] and el > CLOSED_HOLD: nm = FALLBACK[k]       # 눈 감은 얼굴은 오래 두지 않는다
                if who == k and cur[0] <= tm <= cur[1]:
                    if level(cur[3], int((tm - cur[0]) * rate)) > 0.02 and (f // 3) % 2 == 0: op = True
                    hop = (tm - cur[0]) / 0.3                        # 말을 시작할 때 살짝 한 번
                    pass   # 몸은 움직이지 않는다(입·눈만)
            sp = face(k, nm, op, f in blinks[k]); x, y = pos[k]
            pk = nm if (nm and f"{nm}-a" in S[k]) else "base"
            if pk != PREV[k][0]: PREV[k] = (pk, PREV[k][2] if PREV[k][2] is not None else sp, sp, f)
            else: PREV[k] = (pk, PREV[k][1], sp, PREV[k][3])
            a_ = (f - PREV[k][3]) / 3.0
            if False:   # 겹쳐 바꾸면 얼굴이 두 겹으로 보여서 바로 바꾼다   # 자세가 바뀔 때 0.1초 이어 붙이기
                ia = im.copy(); ia.paste(PREV[k][1], (x, y + dy), PREV[k][1])
                ib = im.copy(); ib.paste(sp, (x, y + dy), sp)
                im = Image.blend(ia, ib, a_); dr = ImageDraw.Draw(im)
            else: im.paste(sp, (x, y + dy), sp)
        sb = next((s for s in subs if s[0] - 0.03 <= tm < s[1] + (GAP if s is subs[-1] or True else 0)), None)
        sb = next((s for s in reversed(subs) if tm >= s[0] - 0.03), None) if cur else None
        if sb and cur:
            _, _, k, lines, keys = sb; bh = 74 * len(lines) + 104; top = 1050 - bh // 2
            if k != prev_who: prev_who = k; who_t = tm
            base_im = im.copy() if tm - who_t < 0.1 else None
            dr.rounded_rectangle([60, top, W - 60, top + bh], radius=36, fill=(247, 247, 250), outline=COL[k], width=6)
            nmt = sc["speakers"][k]["name"][lang]; nw = dr.textlength(nmt, font=f_name); nx = 100 if k == "ijeong" else W - 100 - nw - 40
            dr.rounded_rectangle([nx, top - 32, nx + nw + 40, top + 32], radius=20, fill=COL[k]); dr.text((nx + 20, top - 26), nmt, font=f_name, fill="white")
            yy = top + 48
            for l in lines:
                draw_hl(dr, (W - dr.textlength(l, font=f_sub)) / 2, yy, l, f_sub, keys); yy += 74
            if base_im is not None: im = Image.blend(base_im, im, max(0.15, (tm - who_t) / 0.1))
        ff.stdin.write(im.tobytes())
    ff.stdin.close(); ff.wait(); os.remove(wav_out); os.remove(bed_out)
    print("done", out, round(total, 1), "s", "토막", len(subs), "샷", len(shots))


if __name__ == "__main__":
    main(*sys.argv[1:8])
