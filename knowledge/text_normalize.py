"""Offset-preserving matching text. Evidence always keeps the original characters.

HKEX filings (CALB) use Traditional Chinese. Matching runs on a 1:1 character
mapping so every match position maps back to the exact original span.
"""
from __future__ import annotations

# One character to one character only; offsets must stay aligned.
_PAIRS = (
    '創创長长廣广鵬鹏東东風风龍龙馳驰與与簽签訂订協协議议戶户應应貨货給给電电儲储產产業业際际國国'
    '開开發发項项進进實实現现車车動动鋰锂離离鈉钠鐵铁鹽盐係系經经營营險险場场競竞爭争價价匯汇氣气'
    '變变團团億亿緯纬軒轩寧宁時时衆众眾众寶宝馬马賓宾豐丰華华為为來来達达對对於于個个們们這这將将'
    '從从過过還还後后規规劃划計计擬拟設设廠厂歐欧資资購购買买賣卖銷销裝装載载標标準准術术質质統统'
    '報报數数據据傳传輸输鏈链層层環环節节點点區区縣县處处頭头體体興兴優优勢势領领導导線线細细範范'
    '圍围預预測测確确認认證证審审許许簡简稱称號号碼码聯联關关屬属歸归並并無无幣币萬万額额費费損损'
    '虧亏淨净員员職职書书會会決决選选舉举單单雙双種种類类樣样機机構构庫库滙汇轉转換换級级臺台灣湾'
    '產产務务門门問问題题區区鎳镍鈷钴錳锰鋁铝負负極极膜膜劑剂瓦瓦時时據据續续終终權权利利潤润營营'
    '總总額额勞劳億亿萬万義义裡里愛爱遠远邊边適适難难歷历隨随響响態态鬆松齊齐專专組组織织讓让買买'
    '戰战略略夥伙伴伴獲获驗验證证碳碳飛飞濟济溫温氫氢壓压頻频廢废舊旧蓄蓄熱热禮礼節节紀纪錄录閱阅'
)
TRAD_TO_SIMP = {}
for index in range(0, len(_PAIRS), 2):
    TRAD_TO_SIMP[_PAIRS[index]] = _PAIRS[index + 1]
for key, value in TRAD_TO_SIMP.items():
    if len(key) != 1 or len(value) != 1:
        raise ValueError('Normalization must stay one character to one character')

# Removed before matching: PDF line breaks and soft hyphen artefacts.
_DROPPED = frozenset({'\n', '\r', '­'})


def normalize(text):
    """Return (normalized_text, index_map) where index_map[i] is the original offset."""
    characters, positions = [], []
    for offset, character in enumerate(text):
        if character in _DROPPED:
            continue
        characters.append(TRAD_TO_SIMP.get(character, character))
        positions.append(offset)
    return ''.join(characters), positions


def original_span(index_map, start, end, text_length):
    """Map a normalized half-open interval back to the original text."""
    if start >= end:
        raise ValueError('Empty span')
    first = index_map[start]
    last = index_map[end - 1] + 1
    if not 0 <= first < last <= text_length:
        raise ValueError('Span outside the original text')
    return first, last


def simplify(text):
    return normalize(text)[0]
