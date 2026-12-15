"""번체 대본 검사: 낭독기가 일본어로 읽을 위험이 있는 낱말을 낭독 전에 찾는다.
위험 조건: 일본어 사전에도 있는 한자말이 (1) 줄 맨 앞, (2) 쉼표·마침표 바로 뒤, (3) 한자말뿐인 짧은 줄에 있을 때.
사용: python3 -I render/zh_lint.py script.json [script2.json ...]"""
import sys, json, re
from fugashi import Tagger
T = Tagger()
_A = "氣驛當對會學國戀緣錢體關經驗實傳變來戰樂藥圖讀說觀點數歷應總發斷廣萬與滿惡壞聲靜禮歸榮黃處邊齡權擔單雙獨嚴區舊寫譯擇澤釋轉輕鐵髓燒穩隱顯證賣價畫圓壓醫殘齊濟劑繼續絕綠縣縱稱禪壽據舉戲擴攝敘晝曉條樣歡溫灣營爭狀獻產眞碎祕稻竊臺藝號覺覽謠豐贊踐辭遲鄉醉釀陷隨險雜靈顏餘驅騷髮黑默齒龍內兩勞勵勸參圍團壯奧獎寶專將屬帶廳彈徑從徵德惱慘戶拜搖收效晚曆樓檢歲毆每涉淚淨渴潛濕爐犧獵獸盜盡祿稅穗粹肅脫腦膽臟莊蟲蠶裝譽讓豫賴遞閱隸飮鹽麵"
_B = "気駅当対会学国恋縁銭体関経験実伝変来戦楽薬図読説観点数歴応総発断広万与満悪壊声静礼帰栄黄処辺齢権担単双独厳区旧写訳択沢釈転軽鉄髄焼穏隠顕証売価画円圧医残斉済剤継続絶緑県縦称禅寿拠挙戯拡摂叙昼暁条様歓温湾営争状献産真砕秘稲窃台芸号覚覧謡豊賛践辞遅郷酔醸陥随険雑霊顔余駆騒髪黒黙歯竜内両労励勧参囲団壮奥奨宝専将属帯庁弾径従徴徳悩惨戸拝揺収効晩暦楼検歳殴毎渉涙浄渇潜湿炉犠猟獣盗尽禄税穂粋粛脱脳胆臓荘虫蚕装誉譲予頼逓閲隷飲塩麺"
assert len(_A) == len(_B)
class _JP:
    tab = str.maketrans(_A, _B)
    def convert(self, t): return t.translate(self.tab)
JP = _JP()
HAN = re.compile(r'^[一-鿿]{2,}$')
ZH_ONLY = set('的了嗎呢啊喔吧這那們個還沒都就很也把被給讓從對跟和在是你我他她它麼什怎誰哪裡')  # 중국어에만 쓰이는 글자

def jp_words(clause):
    """절 앞머리에서 일본어 낱말로 읽히는 한자말을 돌려준다."""
    out = []
    for w in T(JP.convert(clause)):
        s = w.surface
        known = not w.is_unk and HAN.match(s) and not (set(s) & ZH_ONLY)
        out.append((s, bool(known)))
    return out

def check(line):
    hits = []
    clauses = [c for c in re.split(r'[，。？！、：；,.?!]', line) if c.strip()]
    for k, c in enumerate(clauses):
        ws = jp_words(c)
        if not ws: continue
        orig0 = c[:len(ws[0][0])]
        if ws[0][1]:
            hits.append(('줄 맨 앞' if k == 0 else '쉼표 뒤', orig0))
        if not (set(c) & ZH_ONLY):
            hits.append(('중국어에만 있는 글자가 없는 절', c))
    return hits

if __name__ == '__main__':
    n = 0
    for p in sys.argv[1:]:
        d = json.load(open(p, encoding='utf8'))
        for i, l in enumerate(d['lines']):
            h = check(l.get('zh-TW', ''))
            if h:
                n += 1
                print(f"{p.split('/')[-2]} {l.get('file', i + 1)}번 ({l['who']}): {l['zh-TW']}")
                for why, w in h: print(f"    {why}: {w}")
    print(f"걸린 줄 {n}개")
