from pythainlp.tokenize import word_tokenize
from pythainlp.corpus.common import thai_words
from pythainlp.util import Trie
_T = Trie(set(thai_words()) | {"มินกยอง", "ซาจู", "ซอริน", "อาจารย์ลี", "เจ้าชะตา", "พัลจา", "ปาจื้อ", "ชิจูซุยเมย์", "จื่อผิง", "ซานมิ่งทงฮุ่ย", "จื่อผิงเจินเฉวียน"})
def tok(text): return word_tokenize(text, custom_dict=_T, engine="newmm")
