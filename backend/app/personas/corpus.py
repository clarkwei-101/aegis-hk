# -*- coding: utf-8 -*-
"""Hong Kong Cantonese scam-script corpus for the Aegis HK Persona Engine.

Every scenario models a real, observed Hong Kong fraud typology.  The corpus
is deliberately written in *written Cantonese* (繁體中文／地道粵語), not
Mandarin-translated Chinese: fraudsters in HK genuinely write like this, and
the personas have to respond in kind.

Structure per scenario
----------------------
``id``              stable slug, e.g. ``sc_imp_support_01``
``typology``        one of the contract's nine typologies
``title_zh``        繁體中文標題
``title_en``        English title (analyst-facing)
``opening_lines``   2-4 fraudster opening messages (Cantonese)
``escalation_tree`` fraudster turn-intent -> persona response node
``target_iocs``     IOC types this scenario is designed to yield
``hk_specifics``    local hooks (轉數快 / 八達通 / 港鐵 / 街貨 ...)
``variants``        ``{"zh": [...], "en": [...]}`` language-switch variants
``risk_cues``       phrases that raise the risk score
``elapsed_minutes`` estimated fraudster time-burn per turn (for metrics)

This module is self-contained: it embeds its own data and exposes
``SCENARIOS`` (a list of fully expanded scenario dicts) plus lookup helpers.
"""

from __future__ import annotations

from typing import Any

CORPUS_VERSION = "1.0.0"

# --------------------------------------------------------------------------
# Typology constants (mirror of the API contract enums)
# --------------------------------------------------------------------------

TYPOLOGIES: tuple[str, ...] = (
    "impersonation_support",
    "guess_who",
    "impersonation_officer",
    "fake_platform_advisor",
    "job_task",
    "escort",
    "loan_credit_card",
    "investment",
    "other",
)

TYPOLOGY_LABELS_ZH: dict[str, str] = {
    "impersonation_support": "假冒客服",
    "guess_who": "猜你個誰",
    "impersonation_officer": "假冒官員／警方",
    "fake_platform_advisor": "假投資／假平台顧問",
    "job_task": "求職刷單／墊底",
    "escort": "陪玩／援交",
    "loan_credit_card": "借貸／信用卡套現",
    "investment": "投資騙局",
    "other": "其他",
}


# --------------------------------------------------------------------------
# Small builders
# --------------------------------------------------------------------------


def _node(
    persona_reply: str,
    extract: list[str] | None = None,
    next_intent: str | None = None,
    persona_state: str = "",
    notes: str = "",
) -> dict[str, Any]:
    """One node of an escalation tree.

    ``extract`` lists the extractor ids the persona is steering towards at
    this point of the conversation; ``next_intent`` is the fraudster turn
    the persona is trying to provoke.
    """
    return {
        "persona_reply": persona_reply,
        "extract": list(extract or []),
        "next": next_intent,
        "persona_state": persona_state,
        "notes": notes,
    }


def _scn(
    sid: str,
    typology: str,
    title_zh: str,
    title_en: str,
    openings: list[str],
    tree: dict[str, dict[str, Any]],
    target_iocs: list[str],
    hk_specifics: list[str],
    risk_cues: list[str] | None = None,
    zh_variants: list[str] | None = None,
    en_variants: list[str] | None = None,
    elapsed_minutes: float = 3.5,
) -> dict[str, Any]:
    """Build one scenario record."""
    return {
        "id": sid,
        "typology": typology,
        "title_zh": title_zh,
        "title_en": title_en,
        "opening_lines": list(openings),
        "escalation_tree": tree,
        "target_iocs": list(target_iocs),
        "hk_specifics": list(hk_specifics),
        "risk_cues": list(risk_cues or []),
        "variants": {"zh": list(zh_variants or []), "en": list(en_variants or [])},
        "elapsed_minutes": elapsed_minutes,
        "corpus_version": CORPUS_VERSION,
    }


SCENARIOS: list[dict[str, Any]] = []

# --------------------------------------------------------------------------
# Scenario corpus
# --------------------------------------------------------------------------

# --- 假冒客服 / impersonation_support --------------------------------------

SCENARIOS.append(
    _scn(
        "sc_imp_support_01",
        "impersonation_support",
        "假冒銀行客服：戶口異常驗證",
        "Fake bank support: account anomaly verification",
        openings=[
            "陳小姐你好，我係恒生銀行嘅客戶服務主任，你個戶口有異常交易，需要即刻驗證，唔好俾人知。",
            "你好，呢度係香港寬頻技術支援，你嘅月費計劃有問題，要你即刻確認身份先可以處理。",
            "你個八達通帳戶疑似被人盜用，我哋需要你提供驗證碼先可以封鎖。",
        ],
        tree={
            "ask_verification": _node(
                "我依家唔喺電腦前面，可唔可以遲啲先？",
                extract=["extract_phone_hk"],
                next_intent="push_urgency",
                persona_state="hesitant",
                notes="延遲戰術",
            ),
            "push_urgency": _node(
                "咁你而家方便講未？我真係好擔心戶口喺度被人郁緊。",
                extract=["extract_phone_hk", "extract_gov_impersonation_contact"],
                next_intent="ask_otp",
            ),
            "ask_otp": _node(
                "驗證碼？我唔記得有收到任何短訊喎……你係讀我個號碼出嚟？",
                extract=["extract_gov_impersonation_contact"],
                next_intent="ask_payment",
            ),
            "ask_payment": _node(
                "你要我轉錢去解除凍結？我唔敢啊，可唔可以叫經理覆我？",
                extract=["extract_fps_id", "extract_bank_account"],
                next_intent="push_urgency",
            ),
        },
        target_iocs=["phone", "fps_id", "bank_account", "domain"],
        hk_specifics=["恒生銀行", "香港寬頻", "八達通", "轉數快 FPS"],
        risk_cues=["即刻驗證", "唔好俾人知", "戶口異常", "驗證碼"],
        zh_variants=["陈小姐你好，我是恒生银行的客服，你账户有异常交易，需要立即验证。"],
        en_variants=[
            "Hi Ms Chan, I'm calling from Hang Seng Bank customer service. There's an unusual transaction on your account that needs immediate verification."
        ],
        elapsed_minutes=4.0,
    )
)

SCENARIOS.append(
    _scn(
        "sc_imp_support_02",
        "impersonation_support",
        "假冒寬頻／電訊商：話數據用完要退款",
        "Fake telco: data exhausted refund scam",
        openings=[
            "你好，我係CSL客戶服務，你個數據包用完咗要退差額，請提供姓名同身份證號碼。",
            "呢度係HKT技術部，你嘅電話線可能有問題，要你按個數字鍵去確認。",
            "我哋係中國移動香港，你嘅月費帳單有欠款，要即刻繳費，否則停機。",
        ],
        tree={
            "ask_identity": _node(
                "身份證號碼？我唔想俾呢啲喎，有冇其他方法？",
                extract=["extract_phone_hk"],
                next_intent="push_urgency",
            ),
            "push_urgency": _node(
                "如果唔confirm就停機，我今日要接單……你可唔可以send個官方link我self verify？",
                extract=["extract_url", "extract_domain"],
                next_intent="ask_otp",
            ),
            "ask_otp": _node(
                "你讀出嚟我寫低先……不過你邊個工號？",
                extract=["extract_gov_impersonation_contact"],
                next_intent="ask_payment",
            ),
            "ask_payment": _node(
                "退差額點解要俾錢我？依家只有我俾錢先喎。",
                extract=["extract_fps_id"],
                next_intent="push_urgency",
            ),
        },
        target_iocs=["phone", "url", "domain", "fps_id"],
        hk_specifics=["CSL", "HKT", "中國移動香港", "月費"],
        risk_cues=["身份證號碼", "停機", "驗證碼", "即刻繳費"],
        zh_variants=["你好，我是CSL客服，你数据套餐已用完需要退款，请提供姓名和身份证号码。"],
        en_variants=[
            "Hi, I am with CSL customer care. Your data package is used up and we need to process a refund, please confirm your name and ID number."
        ],
        elapsed_minutes=3.5,
    )
)

SCENARIOS.append(
    _scn(
        "sc_imp_support_03",
        "impersonation_support",
        "假冒平台客服：話訂閱被自動續費",
        "Fake platform support: auto-renewal charge",
        openings=[
            "你好，我哋係Netflix會員服務，你嘅會員自動續費咗$288，需要你即刻退款但要先核實身份。",
            "Hi, this is Shopee HK support, your account has been charged for an item you didn't order, I'll help you get a refund.",
            "你個Google Play訂閱被改了付款方式，我幫你取消但要你confirm個billing code。",
        ],
        tree={
            "ask_identity": _node(
                "Cancel咗算啦，其實我唔想要嗰$288 refund。",
                extract=["extract_email"],
                next_intent="ask_otp",
            ),
            "ask_otp": _node(
                "你send個確認code去我email啦，我自己睇就得啦。",
                extract=["extract_email", "extract_app_download"],
                next_intent="ask_payment",
            ),
            "ask_payment": _node(
                "要我自己先俾$58『解鎖費』？呢個聽落好怪。",
                extract=["extract_fps_id", "extract_app_download"],
                next_intent="push_urgency",
            ),
        },
        target_iocs=["email", "app_download", "fps_id", "domain"],
        hk_specifics=["$288", "$58", "八達通", "App Store"],
        risk_cues=["自動續費", "核實身份", "解鎖費", "refund"],
        zh_variants=["你好，我是Netflix会员服务，你的会员自动续费了288港元，需要立即退款。"],
        en_variants=[
            "Hi, I am from Shopee HK support. Your account was charged for an item you did not order, I can process the refund."
        ],
        elapsed_minutes=3.0,
    )
)


def _S(
    sid: str,
    typology: str,
    title_zh: str,
    title_en: str,
    openings: str,
    tree: str,
    iocs: str,
    hk: str,
    cues: str,
    zhv: str = "",
    env: str = "",
    elapsed: float = 4.0,
) -> dict[str, Any]:
    """Compact scenario builder.

    ``openings`` is a ``|``-separated list of fraudster opening lines.
    ``tree`` is a ``;``-separated list of
    ``intent=persona_reply~extract_id,extract_id~next_intent`` segments.
    All other string arguments are ``,``-separated lists.
    """
    nodes: dict[str, dict[str, Any]] = {}
    for part in tree.split(";"):
        seg = part.strip()
        if not seg:
            continue
        intent, _, rest = seg.partition("=")
        pieces = rest.split("~")
        reply = pieces[0]
        extract = [x for x in pieces[1].split(",") if x] if len(pieces) > 1 else []
        nxt = pieces[2] if len(pieces) > 2 and pieces[2] else None
        nodes[intent.strip()] = _node(reply, extract=extract, next_intent=nxt)
    return _scn(
        sid,
        typology,
        title_zh,
        title_en,
        openings=[x for x in openings.split("|") if x],
        tree=nodes,
        target_iocs=[x for x in iocs.split(",") if x],
        hk_specifics=[x for x in hk.split(",") if x],
        risk_cues=[x for x in cues.split(",") if x],
        zh_variants=[x for x in zhv.split("|") if x],
        en_variants=[x for x in env.split("|") if x],
        elapsed_minutes=elapsed,
    )

SCENARIOS.append(
    _S(
        "sc_guess_who_01",
        "guess_who",
        "猜你個誰：孫仔跌倒急要錢",
        "Guess-who: grandchild injured, urgent money",
        openings="阿婆你個孫仔跌咗出嚟，住院要錢，急！|婆婆你個仔阿強出事咗，喺街被人打傷要醫藥費，我係佢朋友。|Hi Auntie, this is Ken, your grandson's classmate. He got into an accident and the hospital needs a deposit right now.",
        tree="ask_identity=你係邊個？我要打俾我個孫仔先，佢電話打唔通。~extract_phone_hk~push_urgency;push_urgency=醫院喺度等緊，你可以send張相我睇下係咪真係佢？~extract_url,extract_domain~ask_payment;ask_payment=要幾多錢先？你話個數我聽，我考慮下先。~extract_fps_id,extract_bank_account~push_urgency",
        iocs="phone,url,domain,fps_id,bank_account",
        hk="急症室,公立醫院,孫仔,阿婆",
        cues="住院要錢,急！,醫藥費",
        zhv="婆婆你儿子阿强出事了，在街上被人打伤要医药费，我是他朋友。",
        env="Hi Auntie, this is Ken, your grandson's classmate. He got into an accident and the hospital needs a deposit right now.",
        elapsed=4.5,
    )
)

SCENARIOS.append(_S("sc_guess_who_02", "guess_who", "猜你個誰：老朋友借錢急用", "Guess-who: old friend needs urgent loan",
    openings="Hi 好耐冇見，我阿強啊，喺深圳做嘢，最近手頭緊想借兩萬，聽日還。|喂，係咪陳太？我係你以前街坊嘅大仔阿榮，屋企出事想借啲周轉。|Hello, this is Michelle from the office. I lost my phone, can you transfer me some cash, I'll pay you back tonight.",
    tree="ask_identity=阿強？我記得你喺深圳做嘢……你可唔可以send個你電話我打返去？~extract_phone_hk~push_urgency;push_urgency=我都係第一次聽你講手頭緊，等我問下老豆先。~extract_telegram_id,extract_whatsapp_id~ask_payment;ask_payment=用轉數快定係碌卡俾你？我可以send你張相片先。~extract_fps_id,extract_bank_account~push_urgency",
    iocs="phone,telegram_id,whatsapp_id,fps_id,bank_account", hk="轉數快,碌卡,八達通,街坊",
    cues="借兩萬,聽日還,周轉,send張相",
    zhv="喂，是不是陈太？我是你以前街坊的大仔阿荣，家里出事想借点周转。",
    env="Hello, this is Michelle from the office. I lost my phone, can you transfer me some cash?",
    elapsed=5.0))

SCENARIOS.append(_S("sc_imp_officer_01", "impersonation_officer", "假冒警務處反詐騙中心", "Impersonated HK police anti-fraud centre",
    openings="你好，呢度係香港警務處反詐騙中心嗎？|你個銀行戶口有異常，需要即刻驗證，唔好俾人知。|我係警隊嘅陳警官，你涉及一宗洗錢案，需要配合調查。",
    tree="verify_officer=你係真警察？我可以打1823問下係咪真嘅喎。~extract_gov_impersonation_contact~push_urgency;push_urgency=你話唔俾人知即係唔可以問人？我覺得好怪。~extract_gov_impersonation_contact~ask_otp;ask_otp=驗證碼我唔會俾你喎，你哋真係唔會咁要求。~~ask_payment;ask_payment=就算係真警察都要法庭紙先可以凍結戶口啦，唔係咁。~extract_fps_id~give_up",
    iocs="phone,fps_id,bank_account,email", hk="香港警務處,反詐騙中心,1823,防騙熱線",
    cues="反詐騙中心,涉及洗錢,即刻驗證,唔好俾人知",
    zhv="你好，请问是香港警务处反诈骗中心吗？", env="Hello, is this the Hong Kong Police anti-fraud centre?",
    elapsed=5.5))

SCENARIOS.append(_S("sc_imp_officer_02", "impersonation_officer", "假冒入境處／稅務局追稅", "Impersonated Immigration / IRD tax collection",
    openings="你好，我係入境處嘅黃主任，你嘅簽證到期未續，要交罰款先可以唔被遣返。|我係稅務局，你有三期利尿稅未交，即刻交清否則會限制你嘅銀行戶口。|Hello, this is the Inland Revenue Department. You have an outstanding tax assessment, please settle it now.",
    tree="ask_identity=我真係冇收到任何信件喎，你send封電郵我睇下先。~extract_email,extract_gov_impersonation_contact~push_urgency;push_urgency=要俾錢先唔畀我走？咁我直接去入境處問清楚囉。~extract_phone_hk~ask_otp;ask_otp=你淨係需要我核對身份啫？我唔會俾code㗎。~extract_domain~ask_payment;ask_payment=我唔會用私人戶口過數俾政府部門嘅，等我搵律師睇下先。~extract_fps_id,extract_bank_account~give_up",
    iocs="email,phone,domain,fps_id,bank_account", hk="入境處,稅務局,利尿稅,簽證,遞解出境",
    cues="罰款,遣返,即刻交清,限制戶口",
    zhv="你好，我是入境处的黄主任，你的签证到期未续，要交罚款才可以不被遣返。",
    env="Hello, this is the Inland Revenue Department. You have an outstanding tax assessment, please settle it now.",
    elapsed=5.0))

SCENARIOS.append(_S("sc_imp_officer_03", "impersonation_officer", "假冒廉署／ICAC 洗錢調查", "Impersonated ICAC money-laundering investigation",
    openings="我係ICAC調查員，你個戶口被用嚟洗錢，要即刻配合提供資金來源證明。|你好，我係廉政公署嘅陳督察，你涉一宗貪污案，需要你轉一筆保證金到安全戶口。|Ms Chan, this is ICAC. Your bank account was used for money laundering, we need your cooperation right now.",
    tree="verify_officer=ICAC有獨立投訴電話喎，我打去問清楚先至繼續。~extract_gov_impersonation_contact~push_urgency;push_urgency=我連自己銀行戶口都唔敢郁，你叫我轉去陌生戶口？~extract_fps_id,extract_bank_account~ask_otp;ask_otp=你淨係想確認我身份？咁你send個委任證明我睇下。~extract_url,extract_domain~ask_payment",
    iocs="phone,fps_id,bank_account,url,domain", hk="ICAC 廉政公署,洗錢,貪污案,安全戶口",
    cues="洗錢,保證金,安全戶口,即刻配合",
    zhv="我是ICAC调查员，你的账户被用来洗钱，要马上配合提供资金来源证明。",
    env="Ms Chan, this is ICAC. Your bank account was used for money laundering, we need your cooperation right now.",
    elapsed=5.0))

SCENARIOS.append(_S("sc_imp_officer_04", "impersonation_officer", "假冒海關：包裹扣關要交清關費", "Fake customs: parcel held for clearing fee",
    openings="你個包裹卡喺海關，需要交$58清關費，逾時就退返。|你好，我係香港海關，你有一個包裹因為申報唔實被扣咗，要即刻繳交$58。|Your parcel is held at Hong Kong Customs, please pay the $58 clearance fee within 24 hours.",
    tree="ask_identity=我個包裹冇order過喎，你send張相我睇下係咩貨先。~extract_url,extract_domain~push_urgency;push_urgency=我唔識上網交費，你叫我去邊個link？~extract_url,extract_app_download~ask_payment;ask_payment=我淨係有八達通，唔識用轉數快，可唔可以教我？~extract_fps_id,extract_phone_hk~push_urgency",
    iocs="url,domain,app_download,fps_id,phone", hk="海關,$58 清關費,八達通,遞解,包裹",
    cues="扣關,清關費,逾時就退返,即刻繳交",
    zhv="你好，我是香港海关，你有一个包裹因为申报不实被扣了，要马上缴交58元。",
    env="Your parcel is held at Hong Kong Customs, please pay the $58 clearance fee within 24 hours.",
    elapsed=3.5))

SCENARIOS.append(_S("sc_fake_platform_01", "fake_platform_advisor", "假投資顧問：免費分析股票賺錢", "Fake investment advisor: free stock tips",
    openings="我係富途嘅投資顧問阿May，你見到唔少人賺錢，有興趣了解下海外股市機會未？|你好，呢度係AASTOCKS嘅認證分析師，我哋團隊每月穩賺 12% 保本，你只需要入金。|Hi, I'm a licensed analyst. I can send you a free trading signal - a 30% return this month, guaranteed.",
    tree="ask_website=你所講嗰個平台有官方網站嗎？我想自己睇下先。~extract_url,extract_domain~ask_app;ask_app=個App要download落嚟？我用手機嘅，可以send個link我？~extract_app_download,extract_url~ask_deposit;ask_deposit=最低要入幾多錢先開到戶口？~extract_minimum_deposit,extract_fps_id~ask_wallet;ask_wallet=我冇用過加密貨幣喎，收地址可以點樣俾我？~extract_crypto_wallet,extract_crypto_wallet_trc20~ask_payment",
    iocs="url,domain,app_download,crypto_wallet,fps_id", hk="富途,AASTOCKS,港鐵,保本,入金",
    cues="穩賺,保本,認證分析師,保證回報",
    zhv="我是富途的投资顾问阿May，你见到不少人赚钱，有兴趣了解下海外股市机会吗？",
    env="Hi, I'm a licensed analyst. I can send you a free trading signal - a 30% return this month, guaranteed.",
    elapsed=6.0))
SCENARIOS.append(_S("sc_fake_platform_02", "fake_platform_advisor", "假Crypto交易所：客戶經紀叫你入金", "Fake crypto exchange: broker asks for deposit",
    openings="Hi, welcome to the VIP desk of Global Crypto, your account is already upgraded to VIP member.|呢個平台每月穩賺 12% 保本，你只需要入金，佣金即刻到。|我可以俾你一個保證嘅投資組合，第一單你只需要付按金$300。",
    tree="ask_website=我可以自己開戶口㗎？個App係邊個㗎？~extract_url,extract_domain~ask_app;ask_app=要我download個APK？我怕中病毒喎，有冇官方網站？~extract_app_download,extract_url~ask_deposit;ask_deposit=先做三單墊底？佣金 30% 即到？我要問下人先。~extract_minimum_deposit~ask_wallet;ask_wallet=我用USDT，send去邊個地址？~extract_crypto_wallet,extract_crypto_wallet_trc20~ask_payment",
    iocs="url,domain,app_download,crypto_wallet,fps_id,bank_account", hk="$300 按金,佣金 30%,USDT TRC20,入金,保本",
    cues="保本,穩賺,VIP 會員,佣金 30%,保證",
    zhv="这个平台每月稳赚12%保本，你只需要入金，佣金即时到账。",
    env="I can give you a guaranteed portfolio, your first order only needs a $300 deposit.",
    elapsed=7.0))

SCENARIOS.append(_S("sc_fake_platform_03", "fake_platform_advisor", "假AI投資顧問：穩賺嘅智能投資組合", "Fake AI advisor: guaranteed smart portfolio",
    openings="你好呀，我係AI投資助理，可以幫你配置穩賺組合，日入$800。|呢個AI系統預測到港股大升，你只要入金就穩賺。|Hi, I am your AI investment assistant, I can guarantee you $800 a day.",
    tree="ask_website=個AI系統用邊個網站登入？~extract_url,extract_domain~ask_app;ask_app=要我裝個App先？send個link我啦~extract_app_download,extract_url~ask_deposit;ask_deposit=日入$800？我要貼多少錢入去先？~extract_minimum_deposit,extract_fps_id~ask_wallet;ask_wallet=USDT地址點樣填？~extract_crypto_wallet,extract_crypto_wallet_trc20~ask_payment",
    iocs="url,domain,app_download,crypto_wallet,fps_id", hk="AI 投資,日入$800,智能投資組合,入金",
    cues="穩賺,保證回報,日入$800,零風險",
    zhv="你好，我是AI投资助理，可以帮你配置稳赚组合，日入800。",
    env="Hi, I am your AI investment assistant, I can guarantee you $800 a day.",
    elapsed=5.5))
SCENARIOS.append(_S("sc_job_task_01", "job_task", "求職刷單：先做三單墊底", "Job scam: three deposit orders as a trial",
    openings="你好，我哋係XX科技，見到你喺求職網投咗履歷，想請你做居家客服。|做任務賺錢，日入$800，做三單墊底佣金30%即到。|Hi, our HR team saw your profile. This is a simple home-based job paying $800 a day.",
    tree="ask_app=工作平台要點樣開戶？要download個App嗎？~extract_app_download,extract_url~ask_deposit;ask_deposit=先做三單墊底？佣金30%即到？我要問下人先~extract_minimum_deposit~ask_payment;ask_payment=第一單要點樣付？用轉數快嗎？~extract_fps_id,extract_bank_account~ask_deposit;ask_wallet=如果有USDT收款，send個地址我~extract_crypto_wallet~ask_payment",
    iocs="app_download,url,fps_id,bank_account,crypto_wallet", hk="刷單,墊底,佣金 30%,居家客服,日入$800",
    cues="墊底,佣金 30%,日入$800,內部推薦",
    zhv="你好，我们是通过招聘网站看到你的简历，想请你做居家客服，日入800。",
    env="Hi, our HR team saw your profile. This is a simple home-based job paying $800 a day.",
    elapsed=5.0))

SCENARIOS.append(_S("sc_job_task_02", "job_task", "外快打字員：先交按金做任務", "Job scam: typist asked to pay a registration deposit",
    openings="見到你喺JobsDB投咗resume，我哋係模特兒公司，想請你做part-time打字員。|我哋會先俾$800按金你做培訓，做完任務佣金即到。|We need a part-time data entry assistant, there is an $800 registration deposit to start.",
    tree="ask_website=公司有冇公司網站？我想睇下係真嘅~extract_url,extract_domain~ask_app;ask_app=個系統要download落嚟先？~extract_app_download~ask_deposit;ask_deposit=按金$800咁多？我要問下屋企人先~extract_minimum_deposit~ask_payment;ask_payment=按金用轉數快交？send個戶口我啦~extract_fps_id,extract_bank_account~ask_payment",
    iocs="url,domain,app_download,fps_id,bank_account", hk="JobsDB,按金 $800,part-time,佣金即到",
    cues="按金,先俾錢,佣金即到,無需經驗",
    zhv="我们是一个模特儿公司，想聘请你做兼职打字员，需要先交800元按金。",
    env="We need a part-time data entry assistant, there is an $800 registration deposit to start.",
    elapsed=4.5))
SCENARIOS.append(_S("sc_escort_01", "escort", "援交／陪玩：預約要交按金", "Escort scam: booking deposit required",
    openings="你好，我係做援交嘅Lisa，你見到廣告啦？我想約今晚。|我哋係高端陪玩會員，入會要交$2000按金，之後可以隨便book。|Hi, I saw your profile, I would like to book you for tonight.",
    tree="ask_website=你哋有冇官方網站或者IG？我想睇下有冇人評價~extract_url,extract_domain,extract_social_handle~ask_app;ask_app=會員App要點download？~extract_app_download,extract_url~ask_payment;ask_payment=按金點交？轉數快定係八達通？send個戶口我~extract_fps_id,extract_bank_account~ask_payment;ask_contact=唔係啦，咁你個電話係幾多？我打返去~extract_phone_hk,extract_whatsapp_id~ask_payment",
    iocs="url,domain,social_handle,app_download,fps_id,bank_account,phone,whatsapp_id",
    hk="援交,陪玩,會員按金 $2000,八達通,book",
    cues="入會按金,先交錢,高端,唔好問太多",
    zhv="你好，我是做援交的Lisa，看到你的广告，想约今晚。",
    env="Hi, I saw your profile, I would like to book you for tonight.",
    elapsed=4.5))
SCENARIOS.append(_S("sc_loan_01", "loan_credit_card", "借貸：話可以低息套現", "Loan scam: low-interest cash-out offer",
    openings="你好，我哋可以唔需要證明即時放款$50,000，只需身份證副本。|信用卡套現，利率好平，手續費要先交$800。|Hi, we can approve a $50,000 loan with no income proof, just an ID copy.",
    tree="ask_website=公司註冊喺邊度？有冇公司網站？~extract_url,extract_domain~ask_identity;ask_identity=身份證副本要send去邊個email？~extract_email~ask_fee;ask_fee=要先交$800手續費？send個戶口我啦~extract_fps_id,extract_bank_account~ask_payment;ask_payment=利息點計？年息係幾多先好~extract_minimum_deposit~ask_identity",
    iocs="url,domain,email,fps_id,bank_account", hk="套現,低息,手續費 $800,身份證副本,放款",
    cues="唔使證明,先交手續費,低息,快速放款",
    zhv="你好，我们可以无需收入证明即时放款五万，只需身份证副本。",
    env="Hi, we can approve a $50,000 loan with no income proof, just an ID copy.",
    elapsed=5.0))
SCENARIOS.append(_S("sc_invest_01", "investment", "假平台：每月穩賺 12% 保本", "Fake platform: 12% monthly guaranteed return",
    openings="呢個平台每月穩賺 12% 保本，你只需要入金。|你好，歡迎來到環球Crypto，本月回報穩賺12%，保本保收益。|This platform guarantees 12% every month, principal protected, just deposit.",
    tree="ask_website=官方網址係邊個？我想自己查清楚先~extract_url,extract_domain~ask_app;ask_app=要落載個App？send個link我~extract_app_download,extract_url~ask_deposit;ask_deposit=最低要入幾多錢？~extract_minimum_deposit~ask_wallet;ask_wallet=用USDT入金，收地址send我啦~extract_crypto_wallet,extract_crypto_wallet_trc20~ask_payment;ask_payment=用轉數快交定係crypto？~extract_fps_id,extract_bank_account~ask_deposit",
    iocs="url,domain,app_download,crypto_wallet,fps_id,bank_account", hk="穩賺 12%,保本,入金,環球Crypto,USDT",
    cues="穩賺,保本,保收益,無風險",
    zhv="这个平台每月稳赚12%保本，你只需要入金。",
    env="This platform guarantees 12% every month, principal protected, just deposit.",
    elapsed=6.5))

SCENARIOS.append(_S("sc_invest_02", "investment", "假投資App：USDT投資回報", "Fake investment app: USDT returns",
    openings="下載我哋嘅投資App，入金USDT就有每日3%回報。|Hi, download our investing app, deposit USDT and earn 3% daily returns.",
    tree="ask_app=App喺邊度download？有冇官方網站？~extract_app_download,extract_url,extract_domain~ask_wallet;ask_wallet=USDT收地址send我~extract_crypto_wallet,extract_crypto_wallet_trc20~ask_payment;ask_payment=要USDT定HKUSD入金？~extract_fps_id,extract_bank_account~ask_deposit",
    iocs="app_download,url,domain,crypto_wallet,fps_id,bank_account", hk="每日 3%,USDT,投資App,入金",
    cues="每日回報,無風險,保證收益",
    zhv="下载我们的投资App，入金USDT就有每日3%回报。",
    env="Hi, download our investing app, deposit USDT and earn 3% daily returns.",
    elapsed=5.5))
SCENARIOS.append(_S("sc_invest_03", "investment", "假項目投資：內測名額保證回報", "Fake project investment: guaranteed return for early backers",
    openings="我哋係新上市嘅區塊鏈項目，內測名額保證3倍回報。|你呢個平台唔係交易所，係我自己嘅項目，穩賺不赔。|This is a new blockchain project, early backers get 3x guaranteed.",
    tree="ask_website=項目有冇官網同白皮書？~extract_url,extract_domain~ask_app;ask_app=下載嘅App係邊個開發？~extract_app_download~ask_wallet;ask_wallet=用USDT付？send地址~extract_crypto_wallet~ask_payment;ask_payment=轉數快都得啦？~extract_fps_id~ask_deposit",
    iocs="url,domain,app_download,crypto_wallet,fps_id", hk="內測名額,區塊鏈項目,3倍回報,白皮書",
    cues="保證3倍,穩賺不賠,內測名額,先到先得",
    zhv="我们是新上市的区块链项目，内测名额保证3倍回报。",
    env="This is a new blockchain project, early backers get 3x guaranteed.",
    elapsed=6.0))

SCENARIOS.append(_S("sc_other_01", "other", "政府現金券優惠：要驗證身份", "Government cash voucher scam: identity verification",
    openings="政府推出了現金券優惠，要你驗證身份先可以領$500。|你好，呢度係政府現金券計劃，需要你驗證身份先可以派錢。|The government launched a cash voucher scheme, you need to verify your identity to claim $500.",
    tree="ask_website=係邊個政府部門？我想喺官網搵你~extract_url,extract_domain~ask_identity;ask_identity=要身份證號碼同地址？~extract_email,extract_gov_impersonation_contact~ask_otp;ask_otp=要SMS驗證碼？我唔會俾喎~extract_gov_impersonation_contact~ask_payment;ask_payment=領券要俾$58「解鎖費」？~extract_fps_id,extract_app_download~ask_payment",
    iocs="url,domain,email,phone,fps_id,app_download", hk="現金券 $500,政府優惠,身份驗證,解鎖費 $58",
    cues="政府優惠,驗證身份,解鎖費,限時",
    zhv="政府推出了现金券优惠，需要你验证身份才可以领500元。",
    env="The government launched a cash voucher scheme, you need to verify your identity to claim $500.",
    elapsed=4.5))
SCENARIOS.append(_S("sc_other_02", "other", "八達通優惠：要開通VIP會員", "Fake Octopus promo: VIP membership first",
    openings="你個八達通有HK$58優惠可用，但要先開通VIP會員。|呢個App有HK$58優惠，但要你交$298開會員先。|There is a HK$58 credit on your account, but you need to activate a VIP membership first.",
    tree="ask_app=個App喺邊度download？有冇官網？~extract_app_download,extract_url,extract_domain~ask_payment;ask_payment=開會員$298點交？~extract_fps_id,extract_bank_account~ask_payment;ask_otp=要驗證碼？~extract_phone_hk~ask_payment",
    iocs="app_download,url,domain,fps_id,bank_account,phone", hk="八達通,HK$58 優惠,VIP 會員,開通",
    cues="先開會員,優惠到账,限時",
    zhv="你八达通有58元优惠，但要先开通VIP会员。",
    env="There is a HK$58 credit on your account, but you need to activate a VIP membership first.",
    elapsed=4.0))

SCENARIOS.append(_S("sc_other_03", "other", "港鐵／政府App更新：要安裝新版本", "Fake MTR/gov app update: install new version",
    openings="港鐵App有新版本，要你重新安裝更新先可以查詢月票。|請下載最新版本嘅政府App，舊版本要即刻更新。|Please download the new MTR app version to keep your Octopus working.",
    tree="ask_app=新版本喺邊度download？send個link我~extract_app_download,extract_url,extract_domain~ask_identity;ask_identity=要你個香港身份證號碼？~extract_email,extract_gov_impersonation_contact~ask_payment;ask_payment=安裝費$88？~extract_fps_id~ask_payment",
    iocs="app_download,url,domain,email,phone,fps_id", hk="港鐵App,八達通,月票,新版本,政府App",
    cues="重新安裝,即刻更新,安裝費",
    zhv="请下载最新版本的港铁App，旧版本要马上更新。",
    env="Please download the new MTR app version to keep your Octopus working.",
    elapsed=4.0))

# --- 假冒客服 / impersonation_support (續) ---------------------------------

SCENARIOS.append(_S(
    "sc_imp_support_04",
    "impersonation_support",
    "假冒Consumer Council：冒充專員追回騙款",
    "Fake Consumer Council officer: recovering scam losses",
    openings="你好，我係消費者委員會嘅專員，我哋收到投訴話你之前被騙咗 $12,800，可以申請全額退款。|Hello, this is the Consumer Council. We have processed a refund of $12,800 for you, please confirm your bank details.",
    tree="ask_identity=消委會有冇官方熱線？我可以打2929 2222問清楚先。~extract_gov_impersonation_contact~push_urgency;push_urgency=退款要填表？我唔想俾身份證畀陌生人。~extract_url,extract_domain~ask_otp;ask_otp=要短訊驗證碼？我唔會俾㗎，個App我download唔到。~extract_app_download,extract_url~ask_payment",
    iocs="phone,url,domain,app_download,fps_id",
    hk="消費者委員會,2929 2222,全額退款,消委會",
    cues="全額退款,申請退款,已處理,確認銀行資料",
    zhv="你好，我是消费者委员会的专员，我们收到投诉说你之前被骗了12800，可以申请全额退款。",
    env="Hello, this is the Consumer Council. We have processed a refund of $12,800 for you.",
    elapsed=5.0))

SCENARIOS.append(_S(
    "sc_imp_support_05",
    "impersonation_support",
    "假冒Delivery公司：包裹派唔到要驗證身份",
    "Fake courier: parcel delivery needs identity check",
    openings="你好，我係順豐嘅派送員，你個包裹派唔到，要你驗證身份先派得。|Hello, this is Lalamove support, your parcel needs a $3 verification fee before delivery.",
    tree="ask_identity=你係邊間公司？我要自己打去官方熱線問。~extract_gov_impersonation_contact,extract_phone_hk~push_urgency;push_urgency=驗證費幾錢？用咩方法交？~extract_fps_id~ask_otp;ask_otp=要我俾身份證號碼？我唔肯。~extract_email~give_up",
    iocs="phone,fps_id,email,domain",
    hk="順豐,派送,派唔到,驗證費 $3",
    cues="派唔到,驗證身份,驗證費,重新輸入資料",
    zhv="你好，我是顺丰的派送员，你的包裹派不到，要你验证身份才可以派送。",
    env="Hello, this is Lalamove support, your parcel needs a $3 verification fee before delivery.",
    elapsed=3.5))

SCENARIOS.append(_S(
    "sc_imp_support_06",
    "impersonation_support",
    "假冒Apple Store：帳戶已被盜用要重設密碼",
    "Fake Apple support: account hacked, reset password",
    openings="你好，我係Apple Store嘅技術支援，你個Apple ID已經俾人盜用咗，需要即刻重設密碼。|Hi, this is Apple Support, your account has been locked due to unusual activity.",
    tree="ask_identity=我淨係喺官網搵到你，唔係打去Apple。~extract_url,extract_domain~push_urgency;push_urgency=重設密碼要send驗證碼？我唔俾喎，有冇其他方法？~extract_email~ask_payment;ask_payment=要付$88「解鎖費」？~extract_fps_id,extract_bank_account~give_up",
    iocs="url,domain,email,fps_id,bank_account",
    hk="Apple Store,Apple ID,技術支援,解鎖費 $88",
    cues="已被盜用,重設密碼,解鎖費,唔正常活動",
    zhv="你好，我是Apple Store的技术支持，你的Apple ID已经被人盗用了，需要马上重设密码。",
    env="Hi, this is Apple Support, your account has been locked due to unusual activity.",
    elapsed=4.5))

SCENARIOS.append(_S(
    "sc_imp_support_07",
    "impersonation_support",
    "假冒地產代理：放盤要交按金",
    "Fake estate agent: deposit to view a flat",
    openings="你好，我係地產代理公司嘅阿May，見到你喺網上查詢過美孚嘅單位，有啲嘢想同你講。|Hi, I'm an estate agent, the flat in Mei Foo you asked about is still available, can we talk privately?",
    tree="ask_website=你哋公司喺邊？有冇牌照可以睇下？~extract_url,extract_domain,extract_merchant_name~push_urgency;push_urgency=睇樓要交按金？幾錢先？~extract_minimum_deposit~ask_payment;ask_payment=按金用轉數快交？send個戶口我~extract_fps_id,extract_bank_account~give_up",
    iocs="url,domain,fps_id,bank_account,email",
    hk="美孚,地產代理,按金,睇樓",
    cues="放盤,按金,私聊,唔好經平台",
    zhv="你好，我是地产代理公司的阿May，见到你在网上查询过美孚的单位，有些事想跟你说。",
    env="Hi, I'm an estate agent, the flat in Mei Foo you asked about is still available.",
    elapsed=5.5))

SCENARIOS.append(_S(
    "sc_imp_support_08",
    "impersonation_support",
    "假冒市政署／水務署：停水要繳費",
    "Fake gov utility: water suspension requires payment",
    openings="你好，我係水務署嘅職員，你個單位因為欠費要停水，即刻繳交 $420 可以避免。|Hello, this is the Water Supplies Department, your account has an outstanding balance and supply will be suspended.",
    tree="ask_identity=水務署有官方網站㗎喎，我自己check咗先。~extract_url,extract_domain~push_urgency;push_urgency=唔係可以到街症先繳費咩？~extract_gov_impersonation_contact~ask_payment;ask_payment=我淨係識用八達通同碌卡，轉數快我未用過。~extract_fps_id,extract_bank_account~give_up",
    iocs="url,domain,fps_id,bank_account,phone",
    hk="水務署,市政署,停水,街症,欠費 $420",
    cues="停水,欠費,即刻繳交,避免斷水",
    zhv="你好，我是水务署的职员，你单位因为欠费要停水，马上缴交420元可以避免。",
    env="Hello, this is the Water Supplies Department, your account has an outstanding balance.",
    elapsed=4.5))

SCENARIOS.append(_S(
    "sc_imp_support_09",
    "impersonation_support",
    "假冒學校：假的獎學金／升學導師",
    "Fake school: scholarship and admissions consultant",
    openings="你好，我係國際學校嘅升學主任，見到你嘅成績想報你一個全額獎學金。|Hi, this is the admissions office, based on your grades you qualify for a full scholarship.",
    tree="ask_identity=獎學金有冇公開名單？我想喺學校網站睇下。~extract_url,extract_domain~push_urgency;push_urgency=要交申請費 $1,500？~extract_minimum_deposit~ask_payment;ask_payment=申請費交去邊個戶口？我send個表格俾你先。~extract_email,extract_fps_id~give_up",
    iocs="url,domain,email,fps_id,bank_account,phone",
    hk="升學主任,全額獎學金,申請費 $1,500,國際學校",
    cues="全額獎學金,申請費,限額名額,導師",
    zhv="你好，我是国际学校的升学主任，见到你的成绩想报你一个全额奖学金。",
    env="Hi, this is the admissions office, based on your grades you qualify for a full scholarship.",
    elapsed=4.0))

SCENARIOS.append(_S(
    "sc_imp_support_10",
    "impersonation_support",
    "假冒保險公司：理赔要取消户口",
    "Fake insurer: claim settlement requires account closure",
    openings="你好，我係保險公司嘅理赔主任，你份保單有一筆 $8,600 賠償，但要取消戶口先可以批。|Hello, this is the insurance claims department. Your policy has an $8,600 settlement pending.",
    tree="ask_identity=理赔要本人到分行？我可以親身去問。~extract_gov_impersonation_contact~push_urgency;push_urgency=取消戶口？咁我之後收唔到保險金㗎喎。~extract_minimum_deposit~ask_payment;ask_payment=要我簽授權書？send個form同聯絡方式我。~extract_email,extract_url~give_up",
    iocs="phone,email,url,fps_id,domain",
    hk="保險公司,理赔主任,取消戶口,簽授權書",
    cues="賠償待批,取消戶口,授權書,批核",
    zhv="你好，我是保险公司的理赔主任，你保单有一笔8600赔偿，但要先注销户口才可以批。",
    env="Hello, this is the insurance claims department. Your policy has an $8,600 settlement pending.",
    elapsed=5.5))

SCENARIOS.append(_S(
    "sc_imp_support_11",
    "impersonation_support",
    "假冒網購平台客服：訂單異常退款",
    "Fake shopping platform: abnormal order, refund processing",
    openings="你好，我係Shopee香港嘅客服，你個訂單有異常投訴，要即刻退款但要先做驗證。|Hi, this is Shopee HK customer service, there is an unusual complaint on your order and we can process a refund.",
    tree="ask_identity=我喺官方App入面chat唔要得咩？唔使撳任何link㗎嘛。~extract_url,extract_domain~push_urgency;push_urgency=要點驗證？send個short link我啦。~extract_app_download,extract_url~ask_payment;ask_payment=要付 $19 退款行政費？~extract_fps_id,extract_phone_hk~give_up",
    iocs="url,domain,app_download,fps_id,phone,email",
    hk="Shopee 香港,訂單異常,退款行政費,官方App",
    cues="異常投訴,退款要驗證,行政費,唔好經官方App",
    zhv="你好，我是Shopee香港的客服，你订单有异常投诉，要马上退款但要先做验证。",
    env="Hi, this is Shopee HK customer service, there is an unusual complaint on your order.",
    elapsed=4.0))

# --- 猜你個誰 / guess_who (續) --------------------------------------------

SCENARIOS.append(_S(
    "sc_guess_who_03",
    "guess_who",
    "猜你個誰：假裝係你個仔打嚟報平安要錢",
    "Guess-who: fake son checking in, needs money",
    openings="媽，我係阿俊啊，我部手機跌咗爛咗，用同事電話打嚟，我加咗新號碼。|Mom, it's Raymond. My phone fell and broke, I'm using a colleague's phone to call you.",
    tree="ask_identity=阿俊？你個電話號碼幾號？我打返去你個常用號碼先。~extract_phone_hk~push_urgency;push_urgency=你send張相我睇下係咪真係你。~extract_url,extract_domain~ask_payment;ask_payment=要幾錢？我要問下你阿媽先，唔可以亂俾。~extract_fps_id,extract_bank_account~give_up",
    iocs="phone,url,domain,fps_id,bank_account",
    hk="常用號碼,加咗新號碼,街坊,報平安",
    cues="手機跌爛,加咗新號碼,急用錢,唔使問爸媽",
    zhv="妈，我是阿俊啊，我手机摔烂了，用同事电话打来，我加了新号码。",
    env="Mom, it's Raymond. My phone fell and broke, I'm using a colleague's phone.",
    elapsed=4.5))

SCENARIOS.append(_S(
    "sc_guess_who_04",
    "guess_who",
    "猜你個誰：假扮同事／上司要你幫忙過數",
    "Guess-who: fake colleague asks for a payment favour",
    openings="Hi, 我係公司嘅finance team 阿Kelvin，我今日放假唔喺 office，可唔可以幫我哋過一轉 $5,000？|你好，我係你上司David，我而家喺開緊會，可唔可以幫手轉一轉報銷費？",
    tree="ask_identity=你係Kelvin？我用手機send個WhatsApp俾你，等你回覆先。~extract_whatsapp_id,extract_phone_hk~push_urgency;push_urgency=我用公司email同你確認下先，唔急喎。~extract_email,extract_domain~ask_payment;ask_payment=過數去邊個戶口？我唔記得收款戶口名。~extract_fps_id,extract_bank_account~give_up",
    iocs="phone,whatsapp_id,email,domain,fps_id,bank_account",
    hk="finance team,報銷費,放假,同事",
    cues="放假,開緊會,幫忙過數,唔使問老細",
    zhv="你好，我是财务部的Kelvin，我今天放假不在办公室，可不可以帮我转一下5000？",
    env="Hi, I'm your boss David, I'm in a meeting right now, can you help transfer an expense?",
    elapsed=3.5))

SCENARIOS.append(_S(
    "sc_guess_who_05",
    "guess_who",
    "猜你個誰：假網友見面要交學費／保證金",
    "Guess-who: online friend asks for an upfront fee",
    openings="Hi，我係Telegram上面識嘅Alex，我哋傾咗好耐，我下個星期想約你去旅行，要你交少少訂金。|你好，係網上認識嘅小美，我哋約好咗見面，你畀$300訂金先至預約到。",
    tree="ask_identity=我哋只係喺網上傾過，你講嘅樣我對唔上。~extract_telegram_id,extract_social_handle~push_urgency;push_urgency=我唔會約陌生人㗎喎，尤其要俾錢。~extract_url,extract_domain~ask_payment;ask_payment=訂金交去邊個戶口？~extract_fps_id,extract_crypto_wallet~give_up",
    iocs="telegram_id,social_handle,url,domain,fps_id,crypto_wallet",
    hk="Telegram,網友,訂金,見面",
    cues="交訂金,見面,旅遊,唔想家人知",
    zhv="你好，是网上认识的小美，我们约好见面，你给300元订金才可以预约。",
    env="Hi, I'm Alex from Telegram, I'd like to plan a trip with you, please send a small deposit.",
    elapsed=6.0))


# --- 假冒政府官員 / impersonation_officer (續) ----------------------------

SCENARIOS.append(_S(
    "sc_imp_officer_05",
    "impersonation_officer",
    "假冒警方：涉案電話要「保釋金」",
    "Impersonated police: bail money for a phone case",
    openings="你好，我係深水埗警署嘅CID，你涉及一宗電話詐騙案，需要交 $3,000 保釋金。|Hello, this is the police. You are implicated in a phone scam case and need to post bail.",
    tree="verify_officer=警方唔會用電話叫我交保釋金㗎，我打1833問下先。~extract_gov_impersonation_contact~push_urgency;push_urgency=你話唔好俾人知？我即刻掛線得㗎喎。~extract_phone_hk~ask_otp;ask_otp=驗證碼我唔會俾，呢個我自己都唔會俾任何人。~~ask_payment;ask_payment=要保釋金都要法院紙㗎嘛，send份文件我睇下。~extract_url,extract_domain~give_up",
    iocs="phone,url,domain,fps_id,bank_account",
    hk="深水埗警署,CID,保釋金,1833",
    cues="涉案,保釋金,唔好俾人知,立即到案",
    zhv="你好，我是深水埗警署的刑事调查员，你涉及一宗电话诈骗案，需要交3000元保释金。",
    env="Hello, this is the police. You are implicated in a phone scam case and need to post bail.",
    elapsed=5.5))

SCENARIOS.append(_S(
    "sc_imp_officer_06",
    "impersonation_officer",
    "假冒廉署／防貪：交「污點證人費」",
    "Impersonated ICAC: witness protection fee",
    openings="我係廉政公署嘅陳督察，你掌握緊貪污集團嘅證據，要交一筆$20,000污點證人安置費。|Hi, this is ICAC, you have evidence against a corruption syndicate and need to post a $20,000 witness fee.",
    tree="verify_officer=ICAC有獨立嘅熱線，我打去ICAC個房問先。~extract_gov_impersonation_contact~push_urgency;push_urgency=污點證人費？我以前做義工都未聽過呢件事。~extract_phone_hk~ask_otp;ask_otp=你淨係想確認我身份？我唔會俾code。~~ask_payment;ask_payment=安置費要交去「安全戶口」？send個戶口名我先。~extract_fps_id,extract_bank_account,extract_merchant_name~give_up",
    iocs="phone,fps_id,bank_account,domain,email",
    hk="廉政公署,貪污集團,污點證人,安全戶口",
    cues="污點證人費,安置費,安全戶口,即時到案",
    zhv="我是廉政公署的陈督察，你掌握着贪污集团的证据，要交2万元污点证人安置费。",
    env="Hi, this is ICAC, you have evidence against a corruption syndicate and need to post a $20,000 witness fee.",
    elapsed=6.0))

SCENARIOS.append(_S(
    "sc_imp_officer_07",
    "impersonation_officer",
    "假冒勞工處／強積金：補繳供款",
    "Impersonated Labour Dept: MPF back-payment demand",
    openings="你好，我係勞工處嘅郭主任，你個強積金戶口供款不足，要即刻補繳 $7,200 同附加費。|Hello, this is the Labour Department, your MPF account is underpaid and you need to settle $7,200 immediately.",
    tree="verify_officer=強積金可以用 MPF 網站查㗎喎，我自己去睇。~extract_url,extract_domain~push_urgency;push_urgency=補繳要即刻？我有份工喎，唔能夠隨時走開。~extract_phone_hk~ask_otp;ask_otp=要身份證副本？我唔會send㗎。~extract_email~ask_payment;ask_payment=補繳費交去邊個戶口？~extract_fps_id,extract_bank_account~give_up",
    iocs="url,domain,phone,email,fps_id,bank_account",
    hk="勞工處,強積金,MPF 網站,補繳 $7,200",
    cues="供款不足,附加費,即刻補繳,逾期罰款",
    zhv="你好，我是劳工处的郭主任，你强积金户口供款不足，要马上补缴7200元和附加费。",
    env="Hello, this is the Labour Department, your MPF account is underpaid and you need to settle $7,200.",
    elapsed=5.0))

SCENARIOS.append(_S(
    "sc_imp_officer_08",
    "impersonation_officer",
    "假冒醫管局／醫院：欠費要停診",
    "Impersonated hospital: outstanding fee, treatment stopped",
    openings="你好，我係醫管局財務部，你喺急症室嘅住院費 $16,400 未繳，要即刻交先可以繼續醫治。|Hello, this is the Hospital Authority finance office, your inpatient fee of $16,400 is unpaid.",
    tree="verify_officer=醫院可以親身去繳費㗎喎，我唔會喺電話交。~extract_gov_impersonation_contact~push_urgency;push_urgency=唔會因為錢唔交就唔醫我啦？我要問醫生。~extract_phone_hk~ask_otp;ask_otp=要我身份證副本？你send個表格我睇下。~extract_email,extract_url~ask_payment;ask_payment=點樣交？八達通都冇咁多錢。~extract_fps_id,extract_bank_account~give_up",
    iocs="phone,email,url,fps_id,bank_account,gov_impersonation_contact",
    hk="醫管局,急症室,住院費,親身繳費",
    cues="住院費未繳,繼續醫治,財務部,即刻交",
    zhv="你好，我是医管局财务部，你在急诊室的住院费16400元未缴，要马上交了才可以继续治疗。",
    env="Hello, this is the Hospital Authority finance office, your inpatient fee of $16,400 is unpaid.",
    elapsed=5.5))

SCENARIOS.append(_S(
    "sc_imp_officer_09",
    "impersonation_officer",
    "假冒水務／電力公司：假冒停水停電逼缴费",
    "Impersonated utility: power cut threat to force payment",
    openings="你好，我係中電客戶服務，你個戶口欠費 $3,800，即刻交錢否則今晚停電。|Hello, this is CLP customer service, you owe $3,800 and your power will be cut tonight unless you pay.",
    tree="verify_officer=中電有 1818 熱線㗎喎，我自己打去問。~extract_gov_impersonation_contact~push_urgency;push_urgency=我屋企有長者，停電唔得㗎喎……但我都要問清楚先。~extract_phone_hk~ask_otp;ask_otp=要驗證碼？我唔會俾喎。~~ask_payment;ask_payment=用八達通繳費可以唔可以？我淨係識得呢個。~extract_fps_id,extract_bank_account~give_up",
    iocs="phone,fps_id,bank_account,domain,email",
    hk="中電,1818,停電,欠費 $3,800",
    cues="今晚停電,欠費,即刻交錢,最後警告",
    zhv="你好，我是中电客户服务，你户口欠费3800元，马上交钱否则今晚停电。",
    env="Hello, this is CLP customer service, you owe $3,800 and your power will be cut tonight unless you pay.",
    elapsed=4.5))

SCENARIOS.append(_S(
    "sc_imp_officer_10",
    "impersonation_officer",
    "假冒入境處：逾期簽證要交「加速審理費」",
    "Impersonated Immigration: visa overstay expedite fee",
    openings="你好，我係入境處簽證組，你嘅簽證逾期咗 42 日，要交 $2,600 加速審理費先可以處理。|Hello, this is the Immigration Department, your visa is 42 days overdue and requires a $2,600 expedite fee.",
    tree="verify_officer=逾期簽證可以親身去入境處查㗎喎，我唔會喺電話交。~extract_gov_impersonation_contact~push_urgency;push_urgency=真係會遣返？我有固定工作喎。~extract_phone_hk~ask_otp;ask_otp=要我俾副本去email？唔得㗎，我唔識得你。~extract_email~ask_payment;ask_payment=費交去邊？~extract_fps_id,extract_bank_account~give_up",
    iocs="phone,email,fps_id,bank_account,url",
    hk="入境處簽證組,逾期簽證,加速審理費,遣返",
    cues="逾期 42 日,加速審理費,即刻繳交,限制出境",
    zhv="你好，我是入境处签证组，你的签证逾期了42天，要交2600元加速审理费才可以处理。",
    env="Hello, this is the Immigration Department, your visa is 42 days overdue and requires a $2,600 expedite fee.",
    elapsed=5.0))

# --- 假平台／假投資顧問 / fake_platform_advisor (續) -----------------------

SCENARIOS.append(_S(
    "sc_fake_platform_04",
    "fake_platform_advisor",
    "假富途／盈透證券：內部消息叫你入金",
    "Fake broker: insider tips with internal chat screenshots",
    openings="你好，我係富途嘅VIP客戶主任，你睇到我個戶口VIP 3級啦，內部群有隻股票會升三倍。|Hi, this is your Futu VIP advisor, I have internal channel info that this stock will triple.",
    tree="ask_website=你係富途？我喺官方App搵你睇下。~extract_url,extract_domain~ask_app;ask_app=VIP 專屬App要download？我用手機嘅可以send個link？~extract_app_download,extract_url~ask_deposit;ask_deposit=要入金幾多先睇到內部群？~extract_minimum_deposit~ask_wallet;ask_wallet=USDT TRC20 地址send我啦。~extract_crypto_wallet,extract_crypto_wallet_trc20~ask_payment",
    iocs="url,domain,app_download,crypto_wallet,fps_id,email",
    hk="富途,盈透證券,VIP 3 級,內部群",
    cues="內部群,VIP 專屬,內幕消息,三倍",
    zhv="你好，我是富途的VIP客户主任，你看到你的户口是VIP 3级，内部群有只股票会升三倍。",
    env="Hi, this is your Futu VIP advisor, I have internal channel info that this stock will triple.",
    elapsed=6.0))

SCENARIOS.append(_S(
    "sc_fake_platform_05",
    "fake_platform_advisor",
    "假ETF／基金推廣：退休儲蓄保證回報",
    "Fake fund promo: guaranteed retirement savings",
    openings="你好，我係安碩嘅基金顧問，你而家放 $50,000 入去，五年後保證有 $120,000。|Hi, I'm an ETF advisor, put $50,000 in now and you're guaranteed $120,000 in five years.",
    tree="ask_website=安碩有官方網站㗎喎，我自己去查。~extract_url,extract_domain~ask_app;ask_app=要裝個App睇持仓？~extract_app_download,extract_url~ask_deposit;ask_deposit=五年保證回報？有咁正？~extract_minimum_deposit~ask_wallet;ask_wallet=如果用USDT呢？send個地址。~extract_crypto_wallet~ask_payment",
    iocs="url,domain,app_download,crypto_wallet,fps_id",
    hk="安碩,ETF,基金顧問,退休儲蓄",
    cues="保證回報,五年後,無風險,政府認可",
    zhv="你好，我是安硕的基金顾问，你现在放5万元进去，五年后保证有12万元。",
    env="Hi, I'm an ETF advisor, put $50,000 in now and you're guaranteed $120,000 in five years.",
    elapsed=6.0))

SCENARIOS.append(_S(
    "sc_fake_platform_06",
    "fake_platform_advisor",
    "假AI股票助手：聲稱用機器學習預測股價",
    "Fake AI stock bot: machine-learning price prediction",
    openings="你好，我係AI選股機械人，我嘅演算法預測恒指下星期升 8%，要VIP先睇到。|Hi, I'm an AI stock bot, my algorithm predicts the Hang Seng will rise 8% next week, VIP only.",
    tree="ask_website=個AI平台喺邊？我想自己試下。~extract_url,extract_domain~ask_app;ask_app=VIP App要download咩？send個APK link。~extract_app_download,extract_url~ask_deposit;ask_deposit=VIP 開通費幾錢？~extract_minimum_deposit,extract_promo_code~ask_payment;ask_payment=點樣俾錢？轉數快定係加密貨幣？~extract_fps_id,extract_crypto_wallet~give_up",
    iocs="url,domain,app_download,fps_id,crypto_wallet,email,promo_code",
    hk="AI 選股,恒指,VIP,演算法",
    cues="預測 8%,VIP 先睇到,演算法,內測名額",
    zhv="你好，我是AI选股机器人，我的算法预测恒指下星期升8%，要VIP才看得到。",
    env="Hi, I'm an AI stock bot, my algorithm predicts the Hang Seng will rise 8% next week, VIP only.",
    elapsed=5.0))


# --- 求職刷單 / job_task (續) ---------------------------------------------

SCENARIOS.append(_S(
    "sc_job_task_03",
    "job_task",
    "假招聘：求職者先買「設備包」",
    "Job scam: buyer asked to buy a device package",
    openings="你好，我哋係跨境電商公司，見到你嘅履歷想請你做客服，入職要先買套設備 $2,400。|Hi, our e-commerce company saw your profile, we need you to buy a $2,400 device kit before starting.",
    tree="ask_website=公司有冇官網同招聘頁？我想睇下。~extract_url,extract_domain~ask_app;ask_app=要裝個POS或者系統App？~extract_app_download,extract_url~ask_deposit;ask_deposit=買設備$2,400？我要問下屋企人先。~extract_minimum_deposit~ask_payment;ask_payment=錢交去邊個戶口？send張卡俾我先。~extract_fps_id,extract_bank_account~give_up",
    iocs="url,domain,app_download,fps_id,bank_account,email",
    hk="跨境電商,設備包 $2,400,入職前,客服",
    cues="先買設備,入職前,公司有限制,回本",
    zhv="你好，我们是跨境电商公司，见到你的履历想请你做客服，入职要先买一套2400元的设备。",
    env="Hi, our e-commerce company saw your profile, we need you to buy a $2,400 device kit before starting.",
    elapsed=5.0))

SCENARIOS.append(_S(
    "sc_job_task_04",
    "job_task",
    "假求職者「面試」：反向求財騙培訓費",
    "Job scam: fake interviewer asks for a training fee",
    openings="Hi, congratulations! You passed the first round. As a foreigner working in HK you need to pay a $900 visa sponsorship fee before onboarding.|你好，恭喜你通過第一輪面試！作為喺香港工作嘅外籍人士，入職前要交 $900 簽證贊助費。|恭喜你！請即時繳交 $900 簽證贊助費以完成入職程序，逾期當作放棄。",
    tree="ask_website=你哋公司網站喺邊？我要自己verify。~extract_url,extract_domain~ask_app;ask_app=要裝個求職App填表？~extract_app_download~ask_deposit;ask_deposit=$900 簽證費？有冇書面文件？~extract_minimum_deposit,extract_email~ask_payment;ask_payment=我冇海外戶口，可以本地轉數快嗎？~extract_fps_id,extract_bank_account~give_up",
    iocs="url,domain,app_download,email,fps_id,bank_account,phone",
    hk="簽證贊助費,入職,onboarding,第一輪面試",
    cues="通過第一輪,簽證費,入職前繳費,外國人",
    zhv="你好，恭喜你通过第一轮面试！作为在香港工作的外籍人士，入职前需要缴纳900元签证赞助费。",
    env="Hi, congratulations! You passed the first round. As a foreigner you need to pay a $900 visa sponsorship fee.",
    elapsed=4.5))

SCENARIOS.append(_S(
    "sc_job_task_05",
    "job_task",
    "刷單群組：TG群「老師傅」帶你返利",
    "Job scam: Telegram 'master' guiding rebate orders",
    openings="加我Telegram @MasterLee888 入群，聽我指令刷單，每單佣金 8%，日入 $2,000。|Hi, join our Telegram group @MasterLee888 and follow my instructions to earn $2,000 a day.",
    tree="ask_app=個群喺邊？我入去睇下先。~extract_telegram_id,extract_url~ask_app;ask_app=要唔要download個做單App？~extract_app_download,extract_url~ask_deposit;ask_deposit=第一單要墊幾多？~extract_minimum_deposit~ask_payment;ask_payment=點俾錢？~extract_fps_id,extract_crypto_wallet~give_up",
    iocs="telegram_id,url,app_download,fps_id,crypto_wallet,bank_account",
    hk="Telegram 群,刷單群,佣金 8%,日入 $2,000",
    cues="刷單,佣金 8%,聽指令,老師傅",
    zhv="加我Telegram @MasterLee888 进群，听我指令刷单，每单佣金8%，日入2000元。",
    env="Hi, join our Telegram group @MasterLee888 and follow my instructions to earn $2,000 a day.",
    elapsed=4.5))

# --- 援交 / escort (續) ---------------------------------------------------

SCENARIOS.append(_S(
    "sc_escort_02",
    "escort",
    "假嫖Discuss：轉介費要先轉數快",
    "Escort scam: referral fee demanded via FPS",
    openings="你好，我係Discuss上見到你嘅post，想約今晚，可以先俾 $600 轉介費。|Hi, I saw your post on Discuss, I would like to book you tonight, there is a $600 referral fee first.",
    tree="ask_website=Discuss有咩ID？你send個profile我睇下。~extract_social_handle,extract_url~ask_app;ask_app=會員App要點download？~extract_app_download,extract_url~ask_payment;ask_payment=轉介費用轉數快交？send個ID我。~extract_fps_id,extract_bank_account~give_up",
    iocs="social_handle,url,app_download,fps_id,bank_account,phone,whatsapp_id",
    hk="Discuss,轉介費 $600,post,會員App",
    cues="轉介費,先俾錢,今晚,唔好問太多",
    zhv="你好，我在Discuss上看到你的post，想约今晚，要先给600元转介费。",
    env="Hi, I saw your post on Discuss, I would like to book you tonight, there is a $600 referral fee.",
    elapsed=5.0))

SCENARIOS.append(_S(
    "sc_escort_03",
    "escort",
    "假模特兒／選角：要求買「拍攝服裝」",
    "Escort scam: fake modelling job requires costume purchase",
    openings="你好，我係模特兒公司嘅經理，想約你影相片，但要先買指定嘅服裝 $1,800。|Hi, I'm a modelling agency manager, we want to book you for a photoshoot but you must buy the specified outfit for $1,800.",
    tree="ask_website=你哋公司喺邊？有冇IG可以睇？~extract_url,extract_domain,extract_social_handle~ask_app;ask_app=我要先睇合約同App。~extract_app_download,extract_email~ask_deposit;ask_deposit=$1,800 服裝費？我唔會咁樣俾錢。~extract_minimum_deposit~ask_payment;ask_payment=錢要交去邊個戶口？~extract_fps_id,extract_bank_account~give_up",
    iocs="url,domain,social_handle,app_download,email,fps_id,bank_account",
    hk="模特兒公司,拍攝服裝 $1,800,選角,合約",
    cues="先買服裝,指定款,公司安排,退件難",
    zhv="你好，我是模特儿公司的经理，想约你拍照片，但要先买指定的1800元服装。",
    env="Hi, I'm a modelling agency manager, we want to book you for a photoshoot but you must buy the outfit.",
    elapsed=4.5))

# --- 借貸／信用卡 / loan_credit_card (續) ---------------------------------

SCENARIOS.append(_S(
    "sc_loan_02",
    "loan_credit_card",
    "信用卡套現：中介收 $1,000 按金",
    "Credit card cash-out: agent asks for $1,000 deposit",
    openings="你好，我哋可以幫你提升信用卡額度，或者套現 $80,000，即時到數|Hi, we can increase your credit limit or cash out HK$80,000 instantly.",
    tree="ask_deposit=套現要收按金 $1,000 先？~extract_minimum_deposit~ask_payment;ask_payment=按金用轉數快交？~extract_fps_id,extract_bank_account~ask_payment;ask_website=公司喺邊？有冇牌照？~extract_url,extract_domain,extract_merchant_name~give_up",
    iocs="fps_id,bank_account,email,phone,domain",
    hk="信用卡套現,提升額度,按金 $1,000,即時到數",
    cues="套現,提升額度,即時到數,無需審批",
    zhv="你好，我们可以帮你提升信用卡额度，或者套现8万元，即时到账。",
    env="Hi, we can increase your credit limit or cash out HK$80,000 instantly.",
    elapsed=4.0))

SCENARIOS.append(_S(
    "sc_loan_03",
    "loan_credit_card",
    "政府中小企融資計劃：假銀行放款",
    "Loan scam: fake SME financing scheme approval",
    openings="你好，我係「大灣區中小企融資計劃」嘅申請主任，你嘅申請已批 $300,000 低息貸款。|Hello, this is the SME Financing Scheme office, your $300,000 loan application has been approved.",
    tree="ask_website=呢個計劃喺政府網站搵唔到喎，你send個link我。~extract_url,extract_domain~ask_identity=要提交身份證同地址？我唔會send喎。~extract_email~ask_deposit=要先交$2,500 擔保金？~extract_minimum_deposit~ask_payment=放款用轉數快入我戶口？~extract_fps_id,extract_bank_account~give_up",
    iocs="url,domain,email,fps_id,bank_account,phone",
    hk="中小企融資計劃,低息貸款 $300,000,申請主任,擔保金",
    cues="已批,擔保金,低息,政府計劃",
    zhv="你好，我是大湾区中小企业融资计划的申请主任，你的申请已批30万元低息贷款。",
    env="Hello, this is the SME Financing Scheme office, your $300,000 loan application has been approved.",
    elapsed=5.5))

SCENARIOS.append(_S(
    "sc_loan_04",
    "loan_credit_card",
    "私人放貸：WhatsApp上借「無需審批」",
    "Loan scam: private lender on WhatsApp, no approval needed",
    openings="你好，我係做私人放貸嘅，要借 $25,000 可以今日放款，唔使收入證明。|Hi, I do private money lending, $25,000 available today, no income proof needed.",
    tree="ask_website=你係持牌放貸人？有冇公司註冊？~extract_url,extract_domain,extract_merchant_name~ask_identity=要身份證副本同自住地址？~extract_email~ask_deposit=要先交$900 行政費？~extract_minimum_deposit~ask_payment=點樣收數？轉數快？~extract_fps_id,extract_bank_account~give_up",
    iocs="url,domain,email,fps_id,bank_account,phone",
    hk="私人放貸,無需審批,持牌放貸人,行政費 $900",
    cues="今日放款,無需收入證明,先交費,低息",
    zhv="你好，我是做私人放贷的，要借2.5万元可以今日放款，不需要收入证明。",
    env="Hi, I do private money lending, $25,000 available today, no income proof needed.",
    elapsed=5.0))

# --- 投資 / investment (續) -----------------------------------------------

SCENARIOS.append(_S(
    "sc_invest_04",
    "investment",
    "假NFT空投：簽名就送 $3,000 NFT",
    "Investment scam: fake NFT airdrop, sign to claim",
    openings="你而家簽名就可以抽獎價值 $3,000 嘅 NFT，機會難得|Hi, sign this wallet message to claim a guaranteed $3,000 NFT airdrop.",
    tree="ask_website=係邊個官方project嘅空投？有冇官網？~extract_url,extract_domain~ask_app=要唔要connect個錢包？~extract_app_download~ask_wallet=簽名要send個地址去你個錢包？~extract_crypto_wallet,extract_crypto_wallet_trc20~ask_payment=要俾gas fee？~extract_fps_id,extract_crypto_wallet~give_up",
    iocs="crypto_wallet,url,social_handle,app_download,fps_id",
    hk="NFT 空投,簽名,gas fee,錢包",
    cues="抽獎,簽名就送,gas fee,限時空投",
    zhv="你现在签名就可以抽奖价值3000美元的NFT，机会难得。",
    env="Hi, sign this wallet message to claim a guaranteed $3,000 NFT airdrop.",
    elapsed=4.5))

SCENARIOS.append(_S(
    "sc_invest_05",
    "investment",
    "假ICO認購：白皮書都係假嘅",
    "Investment scam: fake ICO with forged whitepaper",
    openings="我哋嘅新項目已經上線 ICO，認購額度有限，USDT 入金即刻上線。|Our new project ICO is live, limited allocation, deposit USDT to secure your slot.",
    tree="ask_website=白皮書同官網喺邊？我要睇下先。~extract_url,extract_domain~ask_app=要download個認購App？~extract_app_download,extract_url~ask_wallet=USDT TRC20 地址？~extract_crypto_wallet,extract_crypto_wallet_trc20~ask_payment=仲有啲限制？~extract_minimum_deposit,extract_email~give_up",
    iocs="fps_id,bank_account,crypto_wallet,email,phone,url",
    hk="ICO,認購額度,白皮書,USDT TRC20",
    cues="額度有限,白皮書,保證上漲,認購",
    zhv="我们的新项目已经上线ICO，认购额度有限，USDT入金马上上线。",
    env="Our new project ICO is live, limited allocation, deposit USDT to secure your slot.",
    elapsed=5.5))

SCENARIOS.append(_S(
    "sc_invest_06",
    "investment",
    "假投資顧問：殺豬盤「老師」帶單",
    "Investment scam: pig-butchering 'teacher' calls the trades",
    openings="你好，我係投資老師阿文，跟我買入美團可以賺 25%，我每日直播。|Hi, I'm investment teacher Andy, follow my Meituan buy calls and earn 25%, I livestream daily.",
    tree="ask_website=你哋有冇公開頻道？我想睇下。~extract_url,extract_domain,extract_social_handle~ask_app=要裝個交易App？~extract_app_download,extract_url~ask_deposit=第一次要入金幾多？~extract_minimum_deposit~ask_wallet=USDT 地址？~extract_crypto_wallet~ask_payment=佣金點計？~extract_fps_id,extract_bank_account~give_up",
    iocs="url,domain,social_handle,app_download,crypto_wallet,fps_id,bank_account",
    hk="投資老師,直播帶單,殺豬盤,每日直播",
    cues="老師帶單,保證跟賺,直播,佣金",
    zhv="你好，我是投资老师阿文，跟我买入美团可以赚25%，我每日直播。",
    env="Hi, I'm investment teacher Andy, follow my Meituan buy calls and earn 25%, I livestream daily.",
    elapsed=6.5))

SCENARIOS.append(_S(
    "sc_invest_07",
    "investment",
    "假外匯／差價合約平台：槓桿爆倉收割",
    "Investment scam: fake forex/CFD platform, leverage wipeout",
    openings="你開 50 倍槓桿跟單，保证赚 30%，注册就送 $200 体验金。|Open a 50x leverage copy trade, guaranteed 30% profit, register and get a $200 bonus.",
    tree="ask_website=平台有冇牌照？~extract_url,extract_domain,extract_merchant_name~ask_app=要download交易終端？~extract_app_download,extract_url~ask_deposit=體驗金要點開？~extract_minimum_deposit,extract_promo_code~ask_wallet=入金用USDT？~extract_crypto_wallet,extract_crypto_wallet_trc20~ask_payment=提款幾耐到？~extract_fps_id,extract_bank_account~give_up",
    iocs="url,domain,app_download,crypto_wallet,fps_id,bank_account,promo_code",
    hk="50 倍槓桿,差價合約,體驗金,跟單",
    cues="槓桿,保證 30%,註冊送,提款快",
    zhv="你开50倍杠杆跟单，保证赚30%，注册就送200元体验金。",
    env="Open a 50x leverage copy trade, guaranteed 30% profit, register and get a $200 bonus.",
    elapsed=5.0))


# --- 其他 / other (續) -----------------------------------------------------

SCENARIOS.append(_S(
    "sc_other_04",
    "other",
    "假慈善團體：捐款要先「驗證」身份",
    "Fake charity: donation needs identity verification",
    openings="你好，我係愛心基金會，你獲選為本月資助戶口，捐款 $300 就可以拎 $1,000 超市券。|Hello, this is the Care Foundation, you have been selected for a $300 donation to receive a $1,000 supermarket voucher.",
    tree="ask_website=愛心基金會喺邊？我喺慈善機構名單搵唔到。~extract_url,extract_domain~ask_identity=要身份證副本？~extract_email~ask_payment=捐款點交？~extract_fps_id,extract_bank_account~ask_otp=要短信驗證碼？~extract_phone_hk~give_up",
    iocs="fps_id,bank_account,url,app_download,email,phone",
    hk="愛心基金會,超市券 $1,000,捐款 $300,資助戶口",
    cues="獲選戶口,捐款換券,驗證身份,限時",
    zhv="你好，我是爱心基金会，你获选为本月资助户口，捐款300元就可以领1000元超市券。",
    env="Hello, this is the Care Foundation, you have been selected for a $300 donation to receive a $1,000 voucher.",
    elapsed=4.5))

SCENARIOS.append(_S(
    "sc_other_05",
    "other",
    "假徵婚／交友：要見面先交「會員費」",
    "Fake dating: membership fee before meeting",
    openings="你好，我係交友平台嘅會員阿May，想同你見面，要先開通$680會員。|Hi, I'm May from the dating platform, I'd like to meet you, you need a $680 membership first.",
    tree="ask_website=平台有冇官方網站？我想自己查。~extract_url,extract_domain~ask_app=會員App要點download？~extract_app_download,extract_url~ask_payment=會員費點交？~extract_fps_id,extract_bank_account~ask_contact=可唔可以先俾個電話我打返去？~extract_phone_hk,extract_whatsapp_id~give_up",
    iocs="fps_id,bank_account,url,app_download,phone,whatsapp_id,email",
    hk="交友平台,會員費 $680,開通會員,見面",
    cues="先開會員,會員費,見面禮,唔好問身份",
    zhv="你好，我是交友平台的会员阿May，想同你见面，要先开通680元会员。",
    env="Hi, I'm May from the dating platform, I'd like to meet you, you need a $680 membership first.",
    elapsed=5.0))

SCENARIOS.append(_S(
    "sc_other_06",
    "other",
    "假二手交易平台：買家先付「保證金」",
    "Fake marketplace: buyer pays an upfront deposit",
    openings="你好，我喺Carousell見到你部相機，$4,500，我要先付 $800 保證金鎖貨。|Hi, I saw your camera on Carousell for $4,500, I'll pay an $800 deposit to secure it.",
    tree="ask_website=可唔可以約喺美孚地鐵交收？我唔想轉錢俾陌生人。~extract_url,extract_domain~ask_app=平台有App交易？~extract_app_download~ask_payment=保證金交去邊個戶口？~extract_fps_id,extract_bank_account~ask_contact=你用WhatsApp同我講？send個號碼。~extract_whatsapp_id,extract_phone_hk~give_up",
    iocs="crypto_wallet,url,email,phone,app_download,fps_id,bank_account",
    hk="Carousell,二手交易,保證金 $800,美孚地鐵交收",
    cues="先付保證金,鎖貨,唔接受平台交易,急",
    zhv="你好，我在Carousell看到你的相机，4500元，我先付800元保证金锁货。",
    env="Hi, I saw your camera on Carousell for $4,500, I'll pay an $800 deposit to secure it.",
    elapsed=4.5))

SCENARIOS.append(_S(
    "sc_other_07",
    "other",
    "假政府現金券登記：「攞唔到」要先交費",
    "Fake cash voucher: registration fee to unlock",
    openings="你嘅「消費券」已經批咗，但系統要繳交 $88 登記費先派到錢。|Your cash voucher has been approved but you need to pay an $88 registration fee to release it.",
    tree="ask_website=我喺政府網站搵唔到呢個登記，先問清楚。~extract_url,extract_domain~ask_identity=要身份證號碼？~extract_gov_impersonation_contact,extract_email~ask_otp=要驗證碼？我唔會俾。~extract_phone_hk~ask_payment=登記費$88 用轉數快？send個ID。~extract_fps_id,extract_app_download~give_up",
    iocs="fps_id,phone,bank_account,url,app_download,email",
    hk="消費券,登記費 $88,系統已批,派錢",
    cues="登記費,系統錯誤,已批,限時",
    zhv="你的消费券已经批了，但系统要缴交88元登记费才可以派钱。",
    env="Your cash voucher has been approved but you need to pay an $88 registration fee to release it.",
    elapsed=4.0))

SCENARIOS.append(_S(
    "sc_other_08",
    "other",
    "假影音會員：解鎖成人內容要付款",
    "Fake streaming site: unlock adult content for a fee",
    openings="會員解鎖已通過，只需繳交 $39.9 一次性費用即可睇全套。|Membership unlocked. Just pay a one-time $39.9 fee to watch the full series.",
    tree="ask_website=呢個網站冇見過，你send個網址我睇下。~extract_url,extract_domain~ask_app=要裝個播放器？~extract_app_download~ask_payment=一次性費用點交？~extract_fps_id,extract_crypto_wallet~ask_contact=可唔可以send個電郵收發票？~extract_email,extract_phone_hk~give_up",
    iocs="url,domain,app_download,fps_id,crypto_wallet,email,phone",
    hk="會員解鎖,一次性費用 $39.9,播放器,睇片",
    cues="已解鎖,一次性費用,全套,系統通知",
    zhv="会员解锁已通过，只需缴交39.9元一次性费用就可以看全套。",
    env="Membership unlocked. Just pay a one-time $39.9 fee to watch the full series.",
    elapsed=3.5))

SCENARIOS.append(_S(
    "sc_other_09",
    "other",
    "假寵物／旅遊寄養：要訂金鎖定檔期",
    "Fake pet boarding: deposit to lock the date",
    openings="你好，我係貓屋主人，你那隻貓聖誕檔期我已經留咗，要 $600 訂金。|Hi, I'm the cat sitter, I've held your cat's Christmas slot, it needs a $600 deposit.",
    tree="ask_website=你間貓屋有冇IG或者網頁？我想睇下評價。~extract_url,extract_domain,extract_social_handle~ask_app=要填個App先確認？~extract_app_download~ask_deposit=訂金$600 唔可以退？~extract_minimum_deposit~ask_payment=訂金交去邊？~extract_fps_id,extract_bank_account~give_up",
    iocs="fps_id,bank_account,url,app_download,email,phone,social_handle",
    hk="貓屋,聖誕檔期,訂金 $600,寄養",
    cues="檔期已留,訂金不退,主人唔接電話,評價",
    zhv="你好，我是猫屋主人，你那只猫的圣诞档期我已经留了，要600元订金。",
    env="Hi, I'm the cat sitter, I've held your cat's Christmas slot, it needs a $600 deposit.",
    elapsed=4.5))

SCENARIOS.append(_S(
    "sc_other_10",
    "other",
    "假彩票／風水佬：要「注」買飛",
    "Fake lottery / feng shui: fee to buy a lucky draw",
    openings="你好，我係風水師，你今年流年唔利，要買一張$2,000嘅「化災符」先轉運。|Hi, I'm a feng shui master, you'll have bad luck this year, buy a $2,000 talisman to turn your fortune.",
    tree="ask_website=你師傅有冇名氣？我想睇下有冇案例。~extract_url,extract_domain,extract_social_handle~ask_identity=要我身份證登記？~extract_email~ask_payment=符金點交？轉數快？~extract_fps_id,extract_bank_account~ask_otp=要我報身份證號碼？~extract_phone_hk~give_up",
    iocs="fps_id,bank_account,email,phone,url,domain",
    hk="風水師,化災符 $2,000,流年不利,轉運",
    cues="流年不利,化災符,轉運,即時生效",
    zhv="你好，我是风水师，你今年流年不利，要买一张2000元的化灾符才可以转运。",
    env="Hi, I'm a feng shui master, you'll have bad luck this year, buy a $2,000 talisman to turn your fortune.",
    elapsed=4.0))

SCENARIOS.append(_S(
    "sc_other_11",
    "other",
    "假加密貨幣客服：幣安／幣圈鎖戶",
    "Fake crypto support: exchange account locked",
    openings="你好，我係幣安嘅客服，你個帳戶因為規例審查要即刻入金 $2,000 先解鎖。|Hi, this is Binance support, your account is under compliance review and needs a $2,000 deposit to unlock.",
    tree="ask_identity=我會自己去官網搵客服，唔會用你個link。~extract_url,extract_domain~ask_otp=驗證碼我唔會俾任何人。~extract_phone_hk~ask_payment=入金$2,000 去邊個錢包？~extract_crypto_wallet,extract_crypto_wallet_trc20~ask_contact=send個電郵俾我，我要問清楚先。~extract_email~give_up",
    iocs="url,domain,crypto_wallet,fps_id,phone,email",
    hk="幣安,合規審查,鎖戶,入金解鎖",
    cues="合規審查,入金額度,解鎖,唔好經官方客服",
    zhv="你好，我是币安的客服，你账户因为合规审查要马上入金2000元才可以解锁。",
    env="Hi, this is Binance support, your account is under compliance review and needs a $2,000 deposit to unlock.",
    elapsed=4.5))

SCENARIOS.append(_S(
    "sc_other_12",
    "other",
    "假免費WiFi／公共WiFi釣魚：驗證頁面",
    "Fake free WiFi portal: credential phishing page",
    openings="你好，呢度係免費WiFi，要你喺portal頁面輸入電話同SMS驗證碼先可以上網。|Hello, this is the free WiFi portal, please enter your phone number and SMS code on the page to connect.",
    tree="ask_app=個portal網址喺邊？send個link我。~extract_url,extract_domain~ask_identity=要電話號碼？~extract_phone_hk~ask_otp=驗證碼我唔會俾，係咪要俾先可以上網？~extract_app_download~ask_payment=會員制要$3/日？~extract_fps_id~give_up",
    iocs="url,domain,phone,app_download,fps_id,email",
    hk="免費WiFi,portal頁面,公共場合,上網",
    cues="輸入驗證碼,portal,免費連線,無需密碼",
    zhv="你好，这里是免费WiFi，要在portal页面输入电话和短信验证码才可以上网。",
    env="Hello, this is the free WiFi portal, please enter your phone number and SMS code to connect.",
    elapsed=3.5))


# --------------------------------------------------------------------------
# Lookup helpers
# --------------------------------------------------------------------------

_SCEN_BY_ID: dict[str, dict[str, Any]] = {s["id"]: s for s in SCENARIOS}


def list_scenarios(typology: str | None = None) -> list[dict[str, Any]]:
    """Every scenario, optionally filtered by ``typology``."""
    if typology is None:
        return list(SCENARIOS)
    return [s for s in SCENARIOS if s.get("typology") == typology]


def get_scenario(scenario_id: str) -> dict[str, Any] | None:
    """One scenario by id, or ``None`` when it is unknown."""
    return _SCEN_BY_ID.get(scenario_id)


def scenarios_by_typology() -> dict[str, list[dict[str, Any]]]:
    """The corpus grouped by typology."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for scenario in SCENARIOS:
        grouped.setdefault(str(scenario.get("typology")), []).append(scenario)
    return grouped


__all__ = [
    "CORPUS_VERSION",
    "TYPOLOGIES",
    "TYPOLOGY_LABELS_ZH",
    "SCENARIOS",
    "list_scenarios",
    "get_scenario",
    "scenarios_by_typology",
]
