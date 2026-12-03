"""Text normalisation, PII masking and entity extraction for the Aegis HK detection engine.

The module is deliberately dependency-light: ``opencc`` is used for
traditional/simplified unification when it is installed, but a small built-in
mapping table keeps the module working (in a degraded but predictable way) when
it is not.  Nothing in here raises on odd input -- text coming from the public
internet is never well formed.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Final

try:  # pragma: no cover - optional dependency
    from opencc import OpenCC as _OpenCC  # type: ignore[import-not-found]

    _CC = _OpenCC("t2s")
except Exception:  # pragma: no cover - optional dependency missing/broken
    _CC = None


# ---------------------------------------------------------------------------
# Traditional -> simplified fallback table (only used when opencc is absent)
# ---------------------------------------------------------------------------
_FALLBACK_T2S: Final[dict[str, str]] = {
    "轉": "转", "賬": "账", "帳": "帐", "驗": "验", "證": "证", "碼": "码",
    "銀": "银", "錢": "钱", "萬": "万", "億": "亿", "東": "东", "車": "车",
    "電": "电", "話": "话", "語": "语", "話": "话", "內": "内", "數": "数",
    "據": "据", "種": "种", "類": "类", "嚴": "严", "時": "时", "問": "问",
    "間": "间", "開": "开", "關": "关", "頭": "头", "邊": "边", "過": "过",
    "還": "还", "給": "给", "讓": "让", "說": "说", "實": "实", "寶": "宝",
    "寧": "宁", "審": "审", "寬": "宽", "導": "导", "尋": "寻", "層": "层",
    "島": "岛", "幣": "币", "帥": "帅", "師": "师", "帶": "带", "幫": "帮",
    "廣": "广", "莊": "庄", "慶": "庆", "應": "应", "廟": "庙", "廢": "废",
    "異": "异", "棄": "弃", "張": "张", "彎": "弯", "歸": "归", "當": "当",
    "錄": "录", "徹": "彻", "徑": "径", "憶": "忆", "憂": "忧", "懷": "怀",
    "態": "态", "戀": "恋", "懇": "恳", "惡": "恶", "驚": "惊", "懼": "惧",
    "慘": "惨", "慣": "惯", "願": "愿", "戰": "战", "執": "执", "擴": "扩",
    "掃": "扫", "揚": "扬", "擾": "扰", "護": "护", "報": "报", "擔": "担",
    "擬": "拟", "掛": "挂", "擠": "挤", "揮": "挥", "損": "损", "撿": "捡",
    "換": "换", "據": "据", "擲": "掷", "攝": "摄", "擺": "摆", "攤": "摊",
    "敵": "敌", "數": "数", "斷": "断", "無": "无", "舊": "旧", "曬": "晒",
    "暫": "暂", "術": "术", "機": "机", "殺": "杀", "雜": "杂", "權": "权",
    "條": "条", "來": "来", "極": "极", "構": "构", "槍": "枪", "標": "标",
    "樹": "树", "樣": "样", "檢": "检", "夢": "梦", "歡": "欢", "歐": "欧",
    "毀": "毁", "畢": "毕", "彙": "汇", "漢": "汉", "湯": "汤", "沒": "没",
    "溝": "沟", "淚": "泪", "淨": "净", "測": "测", "濟": "济", "濃": "浓",
    "濤": "涛", "溫": "温", "灣": "湾", "滿": "满", "濱": "滨", "滅": "灭",
    "燈": "灯", "靈": "灵", "災": "灾", "燦": "灿", "爐": "炉", "點": "点",
    "煉": "炼", "爛": "烂", "燒": "烧", "熱": "热", "營": "营", "爺": "爷",
    "牽": "牵", "獨": "独", "獄": "狱", "貓": "猫", "獻": "献", "現": "现",
    "環": "环", "瑪": "玛", "瓊": "琼", "產": "产", "畫": "画", "異": "异",
    "當": "当", "疊": "叠", "癤": "疖", "療": "疗", "瘋": "疯", "瘡": "疮",
    "癢": "痒", "癲": "癫", "皺": "皱", "盞": "盏", "鹽": "盐", "監": "监",
    "蓋": "盖", "盜": "盗", "盤": "盘", "睜": "睁", "瞞": "瞒", "矯": "矫",
    "礎": "础", "確": "确", "礙": "碍", "禮": "礼", "禍": "祸", "禱": "祷",
    "離": "离", "種": "种", "積": "积", "稱": "称", "穩": "稳", "窮": "穷",
    "竊": "窃", "竈": "灶", "窩": "窝", "競": "竞", "筆": "笔", "築": "筑",
    "篩": "筛", "籌": "筹", "簽": "签", "簡": "简", "籃": "篮", "籤": "签",
    "籲": "吁", "粵": "粤", "糧": "粮", "緊": "紧", "紅": "红", "級": "级",
    "納": "纳", "紙": "纸", "紋": "纹", "細": "细", "組": "组", "終": "终",
    "結": "结", "絕": "绝", "統": "统", "給": "给", "絡": "络", "經": "经",
    "綁": "绑", "線": "线", "練": "练", "緒": "绪", "續": "续", "綠": "绿",
    "維": "维", "網": "网", "綜": "综", "緊": "紧", "線": "线", "縮": "缩",
    "總": "总", "織": "织", "繼": "继", "續": "续", "罰": "罚", "羅": "罗",
    "義": "义", "習": "习", "聞": "闻", "聯": "联", "聰": "聪", "職": "职",
    "聽": "听", "肅": "肃", "腸": "肠", "膚": "肤", "腎": "肾", "腫": "肿",
    "脅": "胁", "膽": "胆", "勝": "胜", "腦": "脑", "膿": "脓", "腳": "脚",
    "臉": "脸", "臘": "腊", "臟": "脏", "艙": "舱", "艦": "舰", "艱": "艰",
    "艷": "艳", "藝": "艺", "節": "节", "蘇": "苏", "藥": "药", "蘭": "兰",
    "處": "处", "號": "号", "衆": "众", "補": "补", "裝": "装", "製": "制",
    "複": "复", "見": "见", "規": "规", "視": "视", "覽": "览", "覺": "觉",
    "親": "亲", "觀": "观", "計": "计", "訂": "订", "認": "认", "討": "讨",
    "讓": "让", "訓": "训", "議": "议", "訊": "讯", "記": "记", "許": "许",
    "設": "设", "訪": "访", "訴": "诉", "診": "诊", "詞": "词", "試": "试",
    "詩": "诗", "話": "话", "該": "该", "詳": "详", "認": "认", "語": "语",
    "誤": "误", "說": "说", "請": "请", "諸": "诸", "課": "课", "調": "调",
    "談": "谈", "謀": "谋", "謊": "谎", "論": "论", "諸": "诸", "謝": "谢",
    "證": "证", "識": "识", "譯": "译", "護": "护", "讀": "读", "變": "变",
    "讓": "让", "貴": "贵", "買": "买", "費": "费", "資": "资", "賽": "赛",
    "贊": "赞", "贏": "赢", "趕": "赶", "趨": "趋", "躍": "跃", "踐": "践",
    "車": "车", "轉": "转", "輪": "轮", "軟": "软", "轟": "轰", "載": "载",
    "輔": "辅", "輝": "辉", "輸": "输", "轄": "辖", "轍": "辙", "辭": "辞",
    "辯": "辩", "農": "农", "迴": "回", "適": "适", "選": "选", "遞": "递",
    "遠": "远", "運": "运", "遷": "迁", "遺": "遗", "邊": "边", "鄉": "乡",
    "醫": "医", "釋": "释", "鋼": "钢", "錄": "录", "錯": "错", "鍵": "键",
    "鎖": "锁", "鎮": "镇", "鏡": "镜", "鐵": "铁", "鑑": "鉴", "長": "长",
    "門": "门", "開": "开", "間": "间", "關": "关", "陣": "阵", "階": "阶",
    "際": "际", "陸": "陆", "陳": "陈", "隊": "队", "隨": "随", "險": "险",
    "雲": "云", "電": "电", "靈": "灵", "響": "响", "頂": "顶", "項": "项",
    "順": "顺", "須": "须", "預": "预", "領": "领", "頻": "频", "顏": "颜",
    "額": "额", "顛": "颠", "風": "风", "飛": "飞", "飯": "饭", "飲": "饮",
    "飾": "饰", "飽": "饱", "餅": "饼", "養": "养", "餓": "饿", "館": "馆",
    "饞": "馋", "馬": "马", "駕": "驾", "驗": "验", "騙": "骗", "驅": "驱",
    "髮": "发", "鬧": "闹", "魚": "鱼", "鮮": "鲜", "鳥": "鸟", "鳴": "鸣",
    "鴨": "鸭", "鵝": "鹅", "鵬": "鹏", "鶴": "鹤", "鷹": "鹰", "鹹": "咸",
    "麥": "麦", "黃": "黄", "黨": "党", "齊": "齐", "齒": "齿", "龍": "龙",
    "龜": "龟", "後": "后", "裡": "里", "隻": "只", "麼": "么", "甚": "甚",
}


def to_simplified(text: str) -> str:
    """Convert traditional Chinese to simplified when possible."""
    if not text:
        return ""
    if _CC is not None:
        try:
            return _CC.convert(text)
        except Exception:  # pragma: no cover - defensive
            pass
    return "".join(_FALLBACK_T2S.get(ch, ch) for ch in text)


# Backwards-compatible private alias used inside this module.
_to_simplified = to_simplified


# ---------------------------------------------------------------------------
# Zero width / invisible characters
# ---------------------------------------------------------------------------
_ZERO_WIDTH: Final[str] = "\u200b\u200c\u200d\u200e\u200f\u2060\ufeff\u00ad\u180e"
_ZERO_WIDTH_RE: Final[re.Pattern[str]] = re.compile(f"[{_ZERO_WIDTH}]")
_INVISIBLE_CATEGORIES: Final[frozenset[str]] = frozenset({"Cf", "Mn"})


def _strip_invisible(text: str) -> str:
    out: list[str] = []
    for ch in text:
        if ch in _ZERO_WIDTH:
            continue
        if unicodedata.category(ch) in _INVISIBLE_CATEGORIES:
            continue
        out.append(ch)
    return "".join(out)


# ---------------------------------------------------------------------------
# Cantonese / obfuscation homophone normalisation
# ---------------------------------------------------------------------------
# Fraudsters swap common characters for visually or phonetically similar ones
# to slip past naive keyword filters ("加微信" -> "加㗎Mic").
_HOMOPHONE_MAP: Final[dict[str, str]] = {
    "㗎": "微",
    "薇": "微",
    "徽": "微",
    "威": "微",
    "噆": "诚",
    "誠": "诚",
    "诚": "诚",
    "转": "转",
    "轉": "转",
    "帐": "帐",
    "賬": "账",
    "账": "账",
    "驗": "验",
    "验": "验",
    "證": "证",
    "证": "证",
    "碼": "码",
    "码": "码",
    "银": "银",
    "銀": "银",
    "仟": "千",
    "萬": "万",
    "蚊": "蚊",
    "呗": "呗",
    "唞": "咩",
}

_HOMOPHONE_PATTERNS: Final[tuple[tuple[re.Pattern[str], str], ...]] = (
    # "加㗎Mic" / "加微讯" / "加weixin" -> "加微信"
    (re.compile(r"加\s*(?:微|薇|徽|威|㗎)\s*(?:信|讯|MIC|Mic|mic|Mei|mei)?"), "加微信"),
    (re.compile(r"(?:微信|weixin|WeChat|wechat|WX)\s*[:：]?"), "加微信"),
    (re.compile(r"加\s*[Ww][Ee][Xx]"), "加微信"),
    # 驗證碼 variants
    (re.compile(r"(?:验|验|验|驗)(?:证|證|征)码|验证码|驗證碼|一次性密码|一次性密碼"), "验证码"),
    (re.compile(r"轉[账賬]|转账|轉帐"), "转账"),
    (re.compile(r"银行|銀行|银|銀"), "银行"),
    (re.compile(r"警察|警隊|警队|警處|警处"), "警察"),
    (re.compile(r"警務處|警务处|警司"), "警务处"),
)


def _apply_homophones(text: str) -> str:
    for pattern, replacement in _HOMOPHONE_PATTERNS:
        text = pattern.sub(replacement, text)
    for src, dst in _HOMOPHONE_MAP.items():
        if src != dst:
            text = text.replace(src, dst)
    return text


def normalize_text(text: str, *, unify_script: bool = True) -> str:
    """Normalise arbitrary text for rule matching.

    Steps: strip invisibles -> NFKC (full width to half width) -> collapse
    whitespace -> traditional/simplified unification -> Cantonese homophone
    normalisation.

    The original text is never mutated in place; callers keep their own copy.
    """
    if not text:
        return ""
    out = _strip_invisible(text)
    out = unicodedata.normalize("NFKC", out)
    out = out.replace("\r\n", "\n").replace("\r", "\n")
    out = re.sub(r"[ \t\u00a0\u3000]+", " ", out)
    out = re.sub(r"\n{3,}", "\n\n", out)
    out = re.sub(r"\s+$", "", out)
    out = out.strip()
    if unify_script:
        out = _to_simplified(out)
    out = _apply_homophones(out)
    return out


# ---------------------------------------------------------------------------
# PII masking
# ---------------------------------------------------------------------------
_RE_EMAIL: Final[re.Pattern[str]] = re.compile(
    r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"
)
_RE_HKID: Final[re.Pattern[str]] = re.compile(
    r"\b(?:[A-Z]{1,2}\s?\d{6}\s?\([0-9A]\)|[A-Z]{1,2}\d{6}[0-9A])\b"
)
_RE_OTP: Final[re.Pattern[str]] = re.compile(
    r"(?:验证码|驗證碼|一次性密码|一次性密碼|动态密码|動態密碼|"
    r"\botp\b|\bOTP\b|security\s*code|verification\s*code|one[-\s]?time\s*(?:code|password))"
    r"[^0-9]{0,10}(\d{4,8})",
    re.IGNORECASE,
)
_RE_BANK_ACCOUNT: Final[re.Pattern[str]] = re.compile(
    r"\b(?:\d{3}[-\s]?\d{6}[-\s]?\d{3}|\d{9,12})\b"
)
_RE_PHONE: Final[re.Pattern[str]] = re.compile(
    r"(?:\+\d{1,3}[\s\-]?)?(?:\(\d{2,4}\)[\s\-]?)?\d{4}[\s\-]?\d{4}\b"
    r"|(?:\+\d{1,3}[\s\-]?)?\d{3}[\s\-]?\d{3}[\s\-]?\d{4}\b"
)
_RE_ADDRESS: Final[re.Pattern[str]] = re.compile(
    r"[0-9]{1,4}\s*(?:室|樓|座|字樓|號|号|大厦|大廈|屋苑|花園|中心|廣場|广场|街|道|路|里|巷|臺|台|座)"
    r"[^\s，。,;；|]{0,18}"
)


def _mask(
    text: str, spans: list[tuple[int, int, str, str]]
) -> tuple[str, list[dict[str, Any]]]:
    """Replace ``spans`` (start, end, type, original) with placeholders."""
    if not spans:
        return text, []
    spans = sorted(spans, key=lambda s: (s[0], s[1]))
    merged: list[tuple[int, int, str, str]] = []
    for span in spans:
        if merged and span[0] < merged[-1][1]:
            continue
        merged.append(span)
    out_parts: list[str] = []
    masks: list[dict[str, Any]] = []
    cursor = 0
    for start, end, mtype, original in merged:
        out_parts.append(text[cursor:start])
        placeholder = f"[{mtype.upper()}]"
        out_parts.append(placeholder)
        masks.append(
            {
                "type": mtype,
                "original": original,
                "placeholder": placeholder,
                "start": start,
                "end": end,
            }
        )
        cursor = end
    out_parts.append(text[cursor:])
    return "".join(out_parts), masks


def mask_pii(text: str) -> tuple[str, list[dict[str, Any]]]:
    """Mask personal identifiable information.

    Returns ``(masked_text, masks)``.  Each mask keeps the *original* value in
    its own field so the caller can still store or show the unmasked value
    without leaking it into the masked body.
    """
    if not text:
        return "", []

    spans: list[tuple[int, int, str, str]] = []

    for m in _RE_EMAIL.finditer(text):
        spans.append((m.start(), m.end(), "email", m.group(0)))
    for m in _RE_HKID.finditer(text):
        spans.append((m.start(), m.end(), "hkid", m.group(0)))
    for m in _RE_OTP.finditer(text):
        spans.append((m.start(1), m.end(1), "otp", m.group(1)))
    for m in _RE_ADDRESS.finditer(text):
        spans.append((m.start(), m.end(), "address", m.group(0)))

    # Bank accounts / long digit runs that are not OTP payloads.
    otp_ranges = {(s, e) for s, e, t, _ in spans if t == "otp"}
    for m in _RE_BANK_ACCOUNT.finditer(text):
        if any(m.start() < e and s < m.end() for s, e in otp_ranges):
            continue
        if any(m.start() < e and s < m.end() for s, e, t, _ in spans if t == "hkid"):
            continue
        spans.append((m.start(), m.end(), "bank_account", m.group(0)))
    for m in _RE_PHONE.finditer(text):
        if any(m.start() < e and s < m.end() for s, e, t, _ in spans if t in {"hkid", "bank_account", "otp"}):
            continue
        spans.append((m.start(), m.end(), "phone", m.group(0)))

    return _mask(text, spans)


# ---------------------------------------------------------------------------
# Language detection
# ---------------------------------------------------------------------------
_CANTONESE_MARKERS: Final[tuple[str, ...]] = (
    "嘅", "咗", "喎", "㗎", "啲", "睇", "唔", "係", "冇", "唔該", "嘞",
    "嚟", "攞", "邊個", "點解", "咁", "嗰", "諗", "俾", "畀", "攰", "傾",
    "食飯", "睇下", "吓", "㗎喇", "咯", "咩", "點", "添", "梗係", "咁啱",
)

_SIMPLIFIED_ONLY: Final[frozenset[str]] = frozenset(
    "们国学电话资产银转账证码处务员专网买卖万亿时问张汉说让还边过给开关"
    "头脸东车轮书长门间难风飞鸟鱼龙气云爱亲众优伙伞伟侧侦俭债倾偿储儿"
    "党内冈军农冲决况冻净凉减凑凤凭击刘别劝办动劳势匀医华协单卫却厂"
    "厅历压厌厕县参双发变叠叶号叹吓吕吗吨听启吴员呛呜咙响哑哗哟唤喷"
    "团园围图圆圣场坏块坚坛坟坠垄垒垦壮声壳备复够夹夺奋奖奥妆妇妈娇娱"
    "婴孙学宁宝实宠审宪宫宾寝寻导寿将尔尘尝层屿岁岂岗岛岭岳峡币帅师"
    "帐带帮广庄庆库应庙废异弃张弥弯归当录彻径忆忧怀态恋恳恶惊惧惨惩"
    "惫惭惯愿戏战扑执扩扫扬扰抚抛护报担拟挂挤挥损捡换据掷摄摆摇摊撑"
    "敌敛数斋断无旧旷显晋晒暂术机杀杂权条来杨极构枢枣枪枫柜标栈树样"
    "桨桩梦检棉棋植楚楼概榄欢欧殴毁毕毙汇汉汤没沟沪泪泽洁洒浅浆浇浊"
    "测济浑浓涛涝涡涣涤润涧涨涩渊渐渔渗温湾湿溃溅滚满滤滥滨滩潜澜灭"
    "灯灵灾灿炉点炼烁烂烛烟烦烧烫热焕营爷牵独狱猎猪猫献玛玮环现玺珑"
    "琼瑶产画畅疗疯疮痒癫皱盏盐监盖盗盘睁瞒矫础确碍礼祸祷离秃种积称"
    "秽稳穷窃窍窜窝窥竞笔筑筛筹签简篮粤粮紧红级纳纸纹细组终结绝统给"
    "络经绑线练绪续绿维网综缩总织继罚罗义习闻联聪职听肃肠肤肾肿胀胁胆"
    "胜脑脓脚脸脏舱舰艰艳艺节苏药兰处号众补装制复见规视览觉亲观计订"
    "认讨让训议讯记许设访诉诊词试诗话该详语误说请诸课调谈谋谎论谢识"
    "译护读变贵买费资赛赞赢赶趋跃践车转轮软轰载辅辉输辖辙辞辩农适选"
    "递远运迁遗乡医释钢错键锁镇镜铁长门间关阵阶际陆陈队随险云电灵响"
    "顶项顺须预领频颜额颠风飞饭饮饰饱饼养饿馆馋马驾验骗驱发闹鱼鲜鸟"
    "鸣鸭鹅鹏鹤鹰咸麦黄党齐齿龙龟"
)

_RE_CJK: Final[re.Pattern[str]] = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
_RE_LATIN: Final[re.Pattern[str]] = re.compile(r"[A-Za-z]")
_RE_JP_KANA: Final[re.Pattern[str]] = re.compile(r"[\u3040-\u30ff]")


def detect_language(text: str) -> str:
    """Heuristic language detection.

    Returns one of ``"yue"``, ``"zh-Hant"``, ``"zh-Hans"``, ``"en"``,
    ``"mixed"``.
    """
    if not text:
        return "en"
    stripped = text.strip()
    if not stripped:
        return "en"

    total = len(stripped)
    cjk = len(_RE_CJK.findall(stripped))
    latin = len(_RE_LATIN.findall(stripped))
    kana = len(_RE_JP_KANA.findall(stripped))

    cjk_ratio = cjk / total
    latin_ratio = latin / total

    cantonese_hits = sum(stripped.count(marker) for marker in _CANTONESE_MARKERS)

    if cjk_ratio >= 0.15 and latin_ratio >= 0.15:
        return "mixed"
    if latin_ratio >= 0.6 and cjk_ratio < 0.1:
        return "en"
    if kana >= 2 and latin_ratio < 0.2:
        return "mixed"
    if cjk_ratio < 0.15:
        return "en"

    if cantonese_hits >= 2:
        return "yue"
    if cantonese_hits == 1 and latin_ratio < 0.1:
        return "yue"

    if any(ch in _SIMPLIFIED_ONLY for ch in stripped):
        return "zh-Hans"
    return "zh-Hant"


# ---------------------------------------------------------------------------
# Entity extraction
# ---------------------------------------------------------------------------
_RE_URL: Final[re.Pattern[str]] = re.compile(
    r"\b(?:https?://|www\.)[^\s一-鿿，。；、！？\"'<>]{3,}", re.IGNORECASE
)
_RE_DOMAIN: Final[re.Pattern[str]] = re.compile(
    r"\b(?:[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?\.)+"
    r"(?:com|net|org|com\.hk|net\.hk|org\.hk|hk|io|co|me|app|xyz|top|info|"
    r"biz|cc|tv|site|online|shop|club|vip|wang|club|store|live|link)\b",
    re.IGNORECASE,
)
_RE_ENTITY_PHONE: Final[re.Pattern[str]] = re.compile(
    r"(?:\+852[\s\-]?)?(?:\(\d{2,4}\)[\s\-]?)?\d{4}[\s\-]\d{4}\b"
    r"|(?:\+852[\s\-]?)\d{4}[\s\-]?\d{4}\b"
    r"|(?:\+86[\s\-]?)?1[3-9]\d{9}\b"
    r"|(?:\+852[\s\-]?)\d{8}\b"
)
_RE_ENTITY_BANK: Final[re.Pattern[str]] = re.compile(
    r"\b(?:\d{3}[\s\-]?\d{6}[\s\-]?\d{3}|\d{9,12})\b"
)
_RE_ENTITY_AMOUNT: Final[re.Pattern[str]] = re.compile(
    r"(?:HKD|HK\$|港币|港幣|港元|人民幣|人民币|RMB|USDT|USDC|TRC20|ERC20)?\s*"
    r"(?:[$￥€£]\s*)?"
    r"(?:\d{1,3}(?:,\d{3})+|\d+(?:\.\d{1,2})?)\s*"
    r"(?:万|萬|千|百萬|亿|億|k|K|m|M|蚊|塊|块|元|圓|圆|蚊)?",
    re.IGNORECASE,
)
_RE_ENTITY_TIME: Final[re.Pattern[str]] = re.compile(
    r"(?:\d{1,2}[:：]\d{2}(?::\d{2})?\s?(?:am|pm|AM|PM)?)"
    r"|(?:今日|今天|明日|明天|即日|今晚|聽晚|听晚|而家|現在|现在|"
    r"上午|下午|中午前|晚上|凌晨|午夜|"
    r"\d{1,2}\s*(?:號|日|分鐘|分钟|小時|小时|星期|禮拜|礼拜|周|星期日|"
    r"週一|週二|週三|週四|週五|週六|週日))\b"
)
_RE_ENTITY_TRANSFER: Final[re.Pattern[str]] = re.compile(
    r"(?:转账|轉賬|轉帳|汇款|匯款|过数|過數|入数|入數|付款|打钱|打錢|"
    r"存钱|存錢|交学费|交學費|交房租|交保费|交保費|"
    r"transfer|deposit|remit|top\s?up|pay\s+(?:to|into))",
    re.IGNORECASE,
)

_INSTITUTIONS: Final[tuple[tuple[str, str], ...]] = (
    ("hsbc", "滙豐銀行"),
    ("hongkong and shanghai", "滙豐銀行"),
    ("汇丰", "滙豐銀行"),
    ("汇丰", "滙豐銀行"),
    ("恆生", "恒生銀行"),
    ("恒生", "恒生銀行"),
    ("hang seng", "恒生銀行"),
    ("中银", "中國銀行(香港)"),
    ("中國銀行", "中國銀行(香港)"),
    ("bochk", "中國銀行(香港)"),
    ("渣打", "渣打銀行"),
    ("standard chartered", "渣打銀行"),
    ("創興", "創興銀行"),
    ("永隆", "永隆銀行"),
    ("永亨", "永亨銀行"),
    ("大有", "大有銀行"),
    ("南商", "南洋商業銀行"),
    ("集友", "集友銀行"),
    ("按揭", "銀行按揭"),
    ("金管局", "香港金融管理局"),
    ("hkma", "香港金融管理局"),
    ("證監會", "香港證監會"),
    ("证监会", "香港證監會"),
    ("sfc", "香港證監會"),
    ("保險局", "香港保險業監管局"),
    ("保监局", "香港保險業監管局"),
    ("警方", "香港警務處"),
    ("警務處", "香港警務處"),
    ("警务处", "香港警務處"),
    ("入境處", "香港入境處"),
    ("入境处", "香港入境處"),
    ("廉政公署", "香港廉政公署"),
    ("廉署", "香港廉政公署"),
    ("海關", "香港海關"),
    ("海关", "香港海關"),
    ("稅務", "香港稅務處"),
    ("水務", "香港水務署"),
    ("電訊", "香港通訊業監管局"),
    ("電信", "香港通訊業監管局"),
    ("cigna", "Cigna"),
    ("aia", "友邦保險"),
    ("友邦", "友邦保險"),
    ("保誠", "保誠"),
    ("prudential", "Prudential"),
    ("apple", "Apple"),
    ("icloud", "iCloud"),
    ("google", "Google"),
    ("microsoft", "Microsoft"),
    ("telegram", "Telegram"),
    ("whatsapp", "WhatsApp"),
    ("微信", "WeChat"),
    ("paypal", "PayPal"),
)


def _extract_with(pattern: re.Pattern[str], text: str, etype: str) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for m in pattern.finditer(text):
        value = m.group(0).strip()
        if not value:
            continue
        found.append({"type": etype, "value": value, "span": [m.start(), m.end()]})
    return found


def extract_entities(text: str) -> list[dict[str, Any]]:
    """Extract scam-relevant entities from ``text``.

    Each entity is ``{"type": str, "value": str, "span": [start, end]}`` where
    the span indexes into ``text``.
    """
    if not text:
        return []
    entities: list[dict[str, Any]] = []
    entities.extend(_extract_with(_RE_URL, text, "url"))
    entities.extend(_extract_with(_RE_DOMAIN, text, "domain"))
    entities.extend(_extract_with(_RE_ENTITY_PHONE, text, "phone"))
    entities.extend(_extract_with(_RE_ENTITY_BANK, text, "bank_account"))
    entities.extend(_extract_with(_RE_ENTITY_AMOUNT, text, "amount"))
    entities.extend(_extract_with(_RE_ENTITY_TIME, text, "time"))
    entities.extend(_extract_with(_RE_ENTITY_TRANSFER, text, "transfer_instruction"))

    lowered = text.lower()
    for needle, canonical in _INSTITUTIONS:
        idx = lowered.find(needle.lower())
        if idx >= 0:
            entities.append(
                {"type": "institution", "value": canonical, "span": [idx, idx + len(needle)]}
            )

    entities.sort(key=lambda e: (e["span"][0], e["span"][1]))
    return entities


# ---------------------------------------------------------------------------
# Obfuscation markers (used by the rule engine)
# ---------------------------------------------------------------------------
_RE_FULLWIDTH_DIGIT: Final[re.Pattern[str]] = re.compile(r"[０-９]")
_RE_CIRCLED: Final[re.Pattern[str]] = re.compile(r"[①-⑳㈠-㈩]")
_RE_ZERO_WIDTH: Final[re.Pattern[str]] = re.compile(f"[{_ZERO_WIDTH}]")


def detect_obfuscation_markers(text: str) -> list[str]:
    """Return a list of obfuscation techniques observed in ``text``."""
    markers: list[str] = []
    if not text:
        return markers
    if _RE_FULLWIDTH_DIGIT.search(text):
        markers.append("fullwidth_digits")
    if _RE_CIRCLED.search(text):
        markers.append("circled_digits")
    if _RE_ZERO_WIDTH.search(text):
        markers.append("zero_width")
    if re.search(r"[a-zA-Z]\s*[\u4e00-\u9fff]|[一-鿿]\s*[a-zA-Z]", text) and re.search(
        r"[a-zA-Z]{2,}", text
    ):
        markers.append("mixed_script")
    if re.search(r"[!?！？]{3,}", text):
        markers.append("punctuation_flood")
    if re.search(r"[\u2020-\u2027\u25aa-\u25fe\u2b00-\u2bff\ufe0f]{3,}", text):
        markers.append("symbol_padding")
    return markers


__all__ = [
    "normalize_text",
    "mask_pii",
    "detect_language",
    "extract_entities",
    "detect_obfuscation_markers",
    "to_simplified",
]
