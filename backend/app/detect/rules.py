# -*- coding: utf-8 -*-
"""Rule engine for Aegis HK — Hong Kong fraud pattern detection.

The rule engine is the *deterministic floor* of the detection stack.  It runs
before, and independently of, any language model, so that:

* the system still works when the LLM is unreachable, and
* every model conclusion can be traced back to concrete textual evidence.

Rules are grouped into four dimensions, mirroring the technical proposal:

``behavior``    what the sender is *asking* the victim to do
``linguistic``  how the message is *written* (pressure, register, obfuscation)
``url``         properties of links and domains
``history``     match against known-bad indicators

Each rule carries a severity from 1-5.  Severity is a *weight*, not a
probability: the fusion scorer applies diminishing returns so that many weak
signals cannot by themselves manufacture a high-risk verdict.
"""

from __future__ import annotations

import re
from typing import Any, Iterable

from .preprocess import to_simplified

RULES_VERSION = "1.0.0"

# --------------------------------------------------------------------------
# Rule catalogue
# --------------------------------------------------------------------------


def _rule(
    rule_id: str,
    dimension: str,
    name_zh: str,
    severity: int,
    patterns: list[str],
    category: str,
    typology_hints: list[str],
    explanation_zh: str,
) -> dict[str, Any]:
    return {
        "id": rule_id,
        "dimension": dimension,
        "name_zh": name_zh,
        "severity": severity,
        "patterns": patterns,
        "category": category,
        "typology_hints": typology_hints,
        "explanation_zh": explanation_zh,
    }


def _script_variants(*chunks: str) -> list[str]:
    """Build regex fragments matching the Traditional and Simplified forms.

    Hong Kong scam material arrives in both scripts and the pre-processor
    unifies them.  Rather than duplicating every rule pattern by hand, the
    rules declare their keywords once and this helper expands each keyword
    into a character class that matches either form.

    The two forms align character-for-character for these terms, so each
    differing position becomes a ``[繁简]`` class.
    """
    out: list[str] = []
    for chunk in chunks:
        traditional = chunk
        simplified = to_simplified(traditional)
        if simplified == traditional:
            out.append(traditional)
            continue
        if len(simplified) != len(traditional):
            # Lengths differ (rare for the terms used here); fall back to the
            # traditional form, which is the primary working language.
            out.append(traditional)
            continue
        pieces: list[str] = []
        for trad_char, simp_char in zip(traditional, simplified):
            if trad_char == simp_char:
                pieces.append(re.escape(trad_char))
            else:
                pieces.append(f"[{re.escape(trad_char)}{re.escape(simp_char)}]")
        out.append("".join(pieces))
    return out




RULE_CATALOGUE: list[dict[str, Any]] = [
    # ---------------- behavior: urgency & pressure ----------------
    _rule(
        "urgent_transfer", "behavior", "催促立即转账／入金", 5,
        [
            r"(立即|即刻|而家|[馬马]上|趁|快啲|[盡尽]快|[趕赶]住)(.{0,6})(轉|匯|入|打|存|付|交)",
            # "打" also means "call" in Cantonese ("打電話畀我" = call me),
            # so a call is not a transfer instruction.
            r"(轉|匯|入|存|付)(.{0,6})([過过]去|畀我|去呢[個个]|到呢[個个])",
            r"打(?!.{0,2}(電話|電|电话|卡))[^\s，。]{0,6}([過过]去|畀我|去呢[個个]|到呢[個个])",
            r"限時|最後(.{0,4})機會|過咗今日|今晚(.{0,4})截止|名額有限|額度有限",
            r"唔好(再)?(問|拖|諗|遲)",
            r"(必[須须]|要即刻|得[馬马]上)(.{0,4})([處处]理|[確确][認认]|[驗验][證证]|操作)",
        ],
        "transfer_solicitation",
        ["loan_credit_card", "job_task", "impersonation_support", "fake_platform_advisor"],
        "訊息以緊迫語氣催促受害者即時轉賬或入金，符合香港詐騙話術的典型特徵。",
    ),
    _rule(
        "secrecy_demand", "behavior", "要求保密／不可告知他人", 4,
        [
            r"(唔好|唔好俾|不要|唔好[話话])(.{0,6})(俾|[話话]畀|告[訴诉]|[講讲]畀)(.{0,4})(人|屋企人|家人|朋友|同事|警察)",
            r"(保密|[機机]密|保密性|唔好畀人知|唔好[話话]畀人知)",
            r"唔好([問问]|[搵揾]|打畀)(.{0,6})([銀银]行|警察|家人|屋企)",
            r"(秘密|[機机]密|私下)(.{0,4})([進进]行|[處处]理|[傾倾]|交易)",
        ],
        "secrecy",
        ["impersonation_officer", "impersonation_support", "fake_platform_advisor"],
        "要求受害者對家人及銀行保密，正是警方與銀行主打的詐騙徵狀，合法機構絕不會如此要求。",
    ),
    _rule(
        "otp_solicitation", "behavior", "索取驗證碼／一次性密碼", 5,
        [
            r"([驗验][證证][碼码]|[驗验][證证]密[碼码]|一次性密[碼码]|短信[驗验][證证][碼码]|短[訊讯][驗验][證证][碼码]|OTP|[動动][態态]密[碼码]|[驗验][證证][號号][碼码])",
            r"(畀|俾|提供|[輸输]入|[話话]畀我)(.{0,6})([驗验][證证][碼码]|密[碼码]|[驗验][證证][碼码][碼码])",
            r"(攞|取)(.{0,4})(短信|短[訊讯])(.{0,4})([驗验][證证][碼码]|密[碼码])",
        ],
        "credential_solicitation",
        ["impersonation_support", "impersonation_officer"],
        "索取銀行或平台驗證碼，是接壤賬戶-takeover 詐騙的直接徵狀，任何機構都不會電話索取。",
    ),
    _rule(
        "credential_solicitation", "behavior", "索取密碼／銀行卡資料", 5,
        [
            r"([銀银]行卡|信用卡|提款卡|扣[賬账]卡)(.{0,6})([號号][碼码]|密[碼码]|[資资]料|[資资]料[庫库]|pin)",
            r"([網网][銀银]|[銀银]行)(.{0,4})(密[碼码]|密[鑰钥]|登入[碼码]|[驗验][證证]|[資资]料)",
            r"(到期日|有效期|cvv|cvc|card number|卡[號号])",
            r"俾我(.{0,4})(密[碼码]|密[碼码]同|[銀银]行卡|卡[號号])",
        ],
        "credential_solicitation",
        ["impersonation_support", "impersonation_officer", "loan_credit_card"],
        "要求提供銀行卡號、密碼或網銀登入資料，屬高危憑證竊取企圖。",
    ),
    _rule(
        "remote_control", "behavior", "要求安裝軟件／遠端控制／共享屏幕", 5,
        [
            r"(下[載载]|安[裝装]|download|install)(.{0,6})([個个]|呢[個个]|)(.{0,4})(app|[應应]用|程式|软件|[軟软]件|APK|软件)",
            r"([遠远]端|[遠远]程)(.{0,4})(控制|操控|操作|接管)",
            r"(共享|分享)(.{0,4})((屏幕|[螢萤]幕|[畫画]面|[畫画]面控制)|(你[個个])(屏幕|[螢萤]幕))",
            r"(anydesk|teamviewer|向日葵|todesk|[遠远]端)(.{0,4})(安[裝装]|[軟软]件|控制)?",
            r"([開开]通|安[裝装])(.{0,4})(安全|保[護护])(.{0,4})(app|程式)",
        ],
        "remote_control",
        ["impersonation_officer", "impersonation_support", "fake_platform_advisor"],
        "誘導安裝遠端控制軟件或共享屏幕，讓詐騙者直接操作受害者裝置，是「戶口接管」類詐騙的核心步驟。",
    ),
    _rule(
        "identity_impersonation_bank", "behavior", "冒充銀行／金融機構", 4,
        [
            r"(恒生|[匯汇][豐丰]|渣打|中[銀银]|[東东][亞亚]|[創创][興兴]|大新|永隆|永亨|集友|南商|信[銀银]|工[銀银]|建行|邮储|[眾众]安|富[衛卫]|保[誠诚]|安盛)(.{0,6})([銀银]行|bank)?",
            r"([銀银]行|金融管理局|金管局|hkma|[證证][監监][會会]|sfc)(.{0,8})([熱热][線线]|客服|客[戶户]服[務务]|中心|代表|[職职][員员])",
            r"【(\.\{1,12\}[銀银]行|.{1,12}Bank)】",
            r"([銀银]行|bank)(.{0,4})(安全(.{0,4})中心|保障中心|防騙中心)",
        ],
        "impersonation_institution",
        ["impersonation_support"],
        "聲稱代表銀行或金融機構，是香港最常見的詐騙開場白之一。",
    ),
    _rule(
        "identity_impersonation_authority", "behavior", "冒充警方／政府機關", 5,
        [
            r"(警[務务][處处]|警察|公安|反[詐诈][騙骗]中心|反[詐诈][騙骗][組组]|adycc|[掃扫][蕩荡]|[執执]法|刑事[偵侦]查)",
            r"(入境[處处]|移民[處处]|[稅税][務务]局|廉政公署|廉署|[檢检]察院|法院|[運运][輸输]署|差[餉饷]物[業业])",
            r"(安全局|廉政署|[證证][監监][會会]|金管局|反洗[錢钱]|aml)(.{0,8})([調调]查|[專专]案|[組组])",
            r"(通[緝缉]|拘捕|[緝缉]拿|涉嫌|洗[錢钱]|[詐诈][騙骗]罪|被捕|[傳传][喚唤])",
        ],
        "impersonation_authority",
        ["impersonation_officer"],
        "冒充執法或政府機關施壓，是最常導致受害者-transfer 大額款項的話術類型。",
    ),
    _rule(
        "identity_impersonation_courier", "behavior", "冒充快遞／外賣／電訊客服", 4,
        [
            r"([順顺][豐丰]|sf express|中通|[圓圆]通|申通|[郵邮]政|香港[郵邮]政|parcel|速[遞递])",
            r"(foodpanda|keeta|美[團团]|淘[寶宝]|拼多多|抖音|小[紅红][書书]|amazon|aliexpress)(.{0,6})(客服|快[遞递]|外[賣卖]|配送)",
            r"(包裹|快递|[貨货]件|外[賣卖]|order)(.{0,4})(卡住|[滯滞]留|查不到|有[問问][題题]|失[敗败])",
            r"([來来][電电])(.{0,4})(攞唔到|打唔到)(.{0,4})(你[個个])([電电][話话]|[號号][碼码])",
            r"(退[訂订]|取消)(.{0,4})(服[務务]|[會会]籍|subscription)",
        ],
        "impersonation_support",
        ["impersonation_support", "job_task"],
        "冒充快遞或平台客服，通常用來把受害者引導至假的「客服」或付款連結。",
    ),
    _rule(
        "investment_promise", "behavior", "保證回報／穩賺承諾", 5,
        [
            r"(保本|保證(.{0,4})賺|穩賺|穩陣|穩定回報|零風險|無風險|包賺|包保)",
            r"(每月|年|日|每周)(.{0,4})([賺赚]|回[報报]|收益|利息|佣金|利[潤润])(.{0,4})[0-9０-９]+\s*%",
            r"([0-9０-９]+)\s*%\s*(回[報报]|收益|利息|佣金|利[潤润]|年化|月息)",
            r"(內部消息|內幕消息|保證(.{0,4})賺|穩賺不赔|包賺不赔)",
            r"(人工智能|ai|量化|跟[單单])(.{0,4})(投[資资]|[賺赚][錢钱]|操[盤盘])",
        ],
        "investment_promise",
        ["investment", "fake_platform_advisor", "job_task"],
        "承諾保本或保證回報，在香港《證券及期貨條例》下屬違規招攬，亦是投資詐騙的標準徵狀。",
    ),
    _rule(
        "job_task_scam", "behavior", "刷單／求職墊底", 4,
        [
            r"(刷[單单]|刷信[譽誉]|刷好[評评]|做任[務务]|[墊垫]底|充[話话][費费]|兼[職职]打字|打字[員员]|客服招聘)",
            r"(先|要)(.{0,4})(交|付|付|做)(.{0,4})(三|幾|1|2|3)(.{0,2})單",
            r"(日|日薪|日[賺赚])(.{0,4})[0-9０-９]+\s*(元|蚊|塊)",
            r"(佣金|抽成|回[報报])(.{0,4})[0-9０-９]+\s*%",
            r"([擔担]保|保底|[無无]需[經经][驗验]|[無无][學学][歷历]要求|居家[辦办]公|手[機机]就能做)",
        ],
        "job_task_scam",
        ["job_task", "escort"],
        "刷單／墊底式求職是港府「刷單騙案」的標準結構，受害者先付小額保證金。",
    ),
    _rule(
        "escort_solicitation", "behavior", "援交／性相關招攬", 4,
        [
            r"(援交|一[線线]|外围|外围|包夜|[過过]夜陪|特殊服[務务]|[樓楼][鳳凤])",
            r"([靚靓]女|model|[車车]模|陪唱|陪[飲饮]|陪酒)",
            r"([訂订]房|酒店)(.{0,6})([鐘钟][點点]|包夜|安排)",
        ],
        "escort",
        ["escort"],
        "援交招攬常用於套取話費、卡片或誘導受害人投資。",
    ),
    _rule(
        "loan_solicitation", "behavior", "貸款／信用卡套現招攬", 4,
        [
            r"([貸贷]款|借[貸贷]|借[錢钱]|套[現现]|私人[貸贷]款|低息|秒批|[無无]需入息[證证]明|包批)",
            r"(信用卡)(.{0,6})(套[現现]|提[現现]|分期)",
            r"([0-9０-９]+)\s*%(\s*利息|利[潤润])?",
            r"(即[時时]|即日|快速)(.{0,4})(批|放款|[過过][數数])",
        ],
        "loan_credit_card",
        ["loan_credit_card", "investment"],
        "高息或無需證明的私人貸款招攬，往往以先交「行政費」或「保證金」為詐騙入口。",
    ),
    _rule(
        "family_impersonation", "behavior", "冒充家人（猜猜我是誰）", 5,
        [
            r"(阿婆|婆婆|奶奶|阿公|太公|太)(.{0,6})(我[係系]|[係系])(.{0,4})(你[個个])?([孫孙]|[孫孙]仔|[孫孙]女|仔|女|囡)",
            r"(你[個个])?([孫孙]仔|[孫孙]女|[孫孙]|仔|女[兒儿]|囡)(.{0,6})(跌咗|出事|意外|住院|急|唔好(.{0,4})講)",
            r"(打跌咗|撞[親亲]|摔[親亲]|出事|住院|急需要[錢钱]|急用[錢钱])",
            r"(我(.{0,4})上唔到堂|我(.{0,4})喺(.{0,2})學校|唔好(.{0,4})講(.{0,4})(俾|畀)(爸|[媽妈]|屋企人)",
            r"(唔好(.{0,4})鬧|唔好(.{0,4})話畀|聽日先講)",
        ],
        "family_impersonation",
        ["guess_who"],
        "冒充孫輩或其他家人，藉情緒壓力索取金錢，是長者受害最集中的詐騙類型。",
    ),
    _rule(
        "lottery_prize", "behavior", "中獎／獎金／稅務詐騙", 4,
        [
            r"(中咗|恭喜)(.{0,6})([獎奖]|[獎奖]金|[獎奖]品|彩票|彩票)",
            r"([領领][獎奖]|[領领]取)(.{0,6})([獎奖]金|[獎奖]品)",
            r"([稅税]|差[餉饷]|水[費费]|[電电][費费])(.{0,6})(欠款|欠[費费]|追[繳缴])",
            r"(政府)(.{0,6})([現现]金券|消[費费]券|派[錢钱]|[補补][貼贴]|津[貼贴])",
        ],
        "lottery_prize",
        ["impersonation_officer", "other"],
        "中獎或政府津貼類詐騙通常要求先繳付「稅項」或「手續費」。",
    ),
    _rule(
        "fake_platform_advisor", "behavior", "假冒投資平台客服／顧問", 4,
        [
            r"(投[資资]|理[財财])(.{0,4})([顧顾][問问]|老[師师]|[導导][師师]|[專专]才|分析[師师]|[經经][紀纪]|assistant)",
            r"(老[師师]傅|老[師师]|[導导][師师])(.{0,4})([帶带][單单]|操[盤盘]|跟[單单]|[內内]幕)",
            r"(VIP|[貴贵][賓宾]|尊享)(.{0,4})([會会][員员]|客[戶户]|[專专][屬属])",
            r"(你[個个])(.{0,4})([戶户]口|[賬账][戶户]|投[資资])(.{0,4})(已(.{0,4})升級|異常|被凍結)",
            r"(入[會会]|[開开][戶户])(.{0,4})([費费]|按金|保[證证]金)",
        ],
        "fake_platform_advisor",
        ["fake_platform_advisor", "investment"],
        "冒充投資平台客服或顧問，實為誘導受害者轉入私人收款賬戶。",
    ),
    _rule(
        "payment_to_third_party", "behavior", "要求轉入第三方／個人戶口", 5,
        [
            r"(轉|匯|打|存|付)(.{0,8})(朋友|同事|第三方|私人|[個个]人)(.{0,4})([戶户]口|[賬账][戶户]|account)",
            r"(公司|[機机][構构])(.{0,4})([戶户]口|[對对]口)(.{0,4})(呢[個个]|以下)",
            r"(代收|代付|[過过][數数]|走[數数])",
            r"(唔係(.{0,4})(公司|官方)(.{0,4})戶口|私人戶口)",
        ],
        "third_party_payment",
        ["investment", "job_task", "loan_credit_card", "fake_platform_advisor"],
        "要求轉入與官方無關的個人或第三方戶口，是資金詐騙中最典型的收款指示。",
    ),
    _rule(
        "crypto_payment", "behavior", "以加密貨幣／USDT 收款", 4,
        [
            r"(usdt|usd\$$|eth|btc|trc20|erc20|ton|比特[幣币]|以太|[穩稳]定[幣币])",
            r"(轉|收|send)(.{0,4})(usdt|crypto|加密[貨货][幣币]|[虛虚][擬拟][貨货][幣币])",
            r"(TRC20|ERC20|BEP20)(.{0,6})(地址|[錢钱]包|wallet)",
            r"([錢钱]包地址|收款地址|wallet address)",
        ],
        "crypto_payment",
        ["investment", "fake_platform_advisor"],
        "以加密貨幣收款可規避銀行追蹤與止損，是投資詐騙的常見收款方式。",
    ),
    _rule(
        "fps_payment", "behavior", "以轉數快／FPS 收款", 4,
        [
            r"(轉數快|轉數[快快]|fps[ _-]?id|fps[ _-]?識別碼|fpsid)",
            r"(收款|收費|入數|付款|轉[數数]|過數|入[賬账]|充值)(.{0,6})(fps|轉數快)",
            r"(用|用 fps|用轉數快)(.{0,4})(收|付|交|轉|入)",
            r"(fps|轉數快)(.{0,6})(號碼|識別碼|id|帳號|賬號)",
        ],
        "fps_payment",
        ["investment", "job_task", "loan_credit_card", "fake_platform_advisor", "impersonation_support"],
        "轉數快（FPS）是香港即時支付系統，騙徒常用它收款，因為款項即時到賬且難以追回。",
    ),
    _rule(
        "authority_threat", "behavior", "威脅法律後果／凍結賬戶", 4,
        [
            r"(會|將|即)(.{0,6})([凍冻][結结]|封[鎖锁]|扣押|限制)(.{0,6})(你[個个])?([戶户]口|[賬账][戶户]|[資资][產产]|[銀银]行)",
            r"(上[訴诉]|通[緝缉]|拘捕|入[獄狱]|坐牢|被告)(.{0,6})?",
            r"(涉嫌|被控|指控)(.{0,4})[一-鿿]{0,4}(罪行|罪)",
            r"(唔(.{0,2})合作(.{0,4}))?(.{0,6})(后果|[後后]果|[負负][責责])",
        ],
        "authority_threat",
        ["impersonation_officer", "loan_credit_card"],
        "以法律或凍結威脅施壓，是公檢法類詐騙的主要施壓手段。",
    ),

    # ---------------- linguistic ----------------
    _rule(
        "threat_language", "linguistic", "威脅恐嚇語氣", 4,
        [
            r"(最後(.{0,4})警告|最後通牒|聽晒你話|你就死(.{0,3})|有你好睇|後果自負)",
            r"(唔好(.{0,4})試|唔好(.{0,4})阻|否則|不然的話|如果不)",
            r"(我(.{0,4})知(.{0,4})你(.{0,4})住址|我(.{0,4})知(.{0,4})你(.{0,4})家人)",
        ],
        "threat",
        ["impersonation_officer", "guess_who"],
        "威脅語氣用於削弱受害者判斷力，屬典型施壓話術。",
    ),
    _rule(
        "excessive_urgency_punctuation", "linguistic", "標點／重複催促異常", 2,
        [
            r"([!！]{3,})",
            r"([?？]{3,})",
            r"( hurry|quickly|urgent|马上|立即|立刻){2,}",
        ],
        "urgency_style",
        ["investment", "job_task", "impersonation_support"],
        "異常的標點與重複催促，屬自動批量發送詐騙訊息的常見特徵。",
    ),
    _rule(
        "obfuscation_markers", "linguistic", "字元混淆／同音字變體", 3,
        [
            r"[vV][lL][cC][aA][rR]e",
            r"(加|加)(.{0,2})(微信|weixin|vx|薇信)",
            r"(薇信|威信|微[訊讯]|v信|VX)",
            r"[0-9０-９]{4,}[a-zA-Z]",
            r"([一-鿿])\1{2,}",
        ],
        "obfuscation",
        ["other"],        "使用同音字或字元替換規避關鍵字過濾，是對抗反詐騙系統的常見手法。",
    ),
    _rule(
        "authoritative_claim", "linguistic", "自稱官方／授權機構", 3,
        [
            r"(官方|official|正[當当]|授[權权]|[認认][證证])(.{0,4})(渠道|通道|客服|平台|[網网]站|[團团][隊队]|公司)",
            r"(代表|代表)(.{0,4})(警[務务][處处]|[銀银]行|政府|[機机][構构]|部[門门])",
            r"(唯一|唯一官方|指定)(.{0,4})(平台|渠道|[網网]站|代理)",
        ],
        "authority_claim",
        ["impersonation_support", "impersonation_officer", "fake_platform_advisor"],
        "自稱官方或唯一授權渠道，用以建立受害者信任。",
    ),
    _rule(
        "mixed_language_financial", "linguistic", "中英夾雜金融術語", 2,
        [
            r"(account|deposit|withdraw|transfer|balance|profit|invest|wallet|app)\b",
            r"[一-鿿](account|deposit|wallet|balance)\b",
        ],
        "code_switching",
        ["investment", "fake_platform_advisor"],
        "中英夾雜的金融術語常見於針對跨境受害人、以外語平台客服作招。",
    ),
    _rule(
        "asking_to_click_link", "linguistic", "引導點擊連結／掃碼", 3,
        [
            r"([點点][擊击]|[點点]一下|[撳揿]一下|[撳揿]呢度|click)(.{0,6})([連连][結结]|[鏈链]接|[網网]址|link|以下)",
            r"([掃扫]描|[掃扫]一扫|scan)(.{0,6})(二[維维][碼码]|qr|code)",
            r"(登入|登入|login)(.{0,4})(以下|呢[個个])(.{0,4})([網网]址|[連连][結结]|平台)",
        ],
        "link_lure",
        ["impersonation_support", "impersonation_officer", "investment", "fake_platform_advisor"],
        "引導點擊連結或掃碼，是釣魚與假平台的第一步。",
    ),

    # ---------------- url ----------------
    _rule(
        "suspicious_tld", "url", "可疑頂級域名", 3,
        [
            r"\b[a-z0-9-]+\.(top|xyz|vip|icu|click|link|wang|club|cc|cyou|monster|buzz|rest|live|space|store|shop|work|ltd|link)\b",
        ],
        "suspicious_domain",
        ["impersonation_support", "fake_platform_advisor"],
        "使用高風險頂級域名（.top/.xyz/.vip 等），是詐騙網站的常見特徵。",
    ),
    _rule(
        "brand_impersonation_domain", "url", "域名仿冒知名品牌", 4,
        [
            r"\b[a-z0-9-]*(hkbanks?|hkbank|hangseng|hsbc|standardchartered|bochk|apple|icloud|alipay|wechat|whatsapp|telegram|binance|okx|bybit|crypto|invest|profit|guarantee|vip|verify|secure|wallet)[a-z0-9-]*\.(com|net|org|hk|cc|top|xyz|vip|co|io|app|link|info)\b",
        ],
        "brand_impersonation",
        ["impersonation_support", "impersonation_officer"],
        "域名包含知名機構字樣但非官方網域，屬品牌仿冒式釣魚。",
    ),
    _rule(
        "credential_path_keyword", "url", "連結路徑含驗證／登入關鍵字", 4,
        [
            r"https?://[^\s]*/(verify|verification|login|signin|sign-in|auth|account|update|secure|confirm|recover|reset|login\.php|auth)\b",
            r"https?://[^\s]*\?(?:.*\b(token|session|account|id|card)\b)",
        ],
        "credential_lure",
        ["impersonation_support", "impersonation_officer"],
        "連結路徑直接指向登入或驗證頁面，是憑證竊取型釣魚的標準形態。",
    ),
    _rule(
        "shortlink", "url", "短鏈接", 3,
        [
            r"https?://(bit\.ly|tinyurl\.com|t\.co|goo\.gl|is\.gd|cutt\.ly|rb\.gy|shorturl\.at|rebrand\.ly|lnkd\.in|t\.ly)\S+",
        ],
        "shortlink",
        ["impersonation_support", "investment", "other"],
        "短鏈接隱藏真實目標域名，阻止用戶預判風險。",
    ),
    _rule(
        "ip_direct_url", "url", "以 IP 位址直接連線", 4,
        [
            r"https?://(\d{1,3}\.){3}\d{1,3}(:\d+)?",
        ],
        "ip_url",
        ["other"],
        "直接以 IP 位址提供服務的網站，幾乎必然為短期運作的詐騙站。",
    ),
    _rule(
        "non_https", "url", "登入類連結未使用 HTTPS", 2,
        [
            r"http://[^\s]*(login|verify|secure|bank|account|pay|wallet)",
        ],
        "non_https",
        ["impersonation_support", "other"],
        "登入或付款用途的連結未使用加密傳輸，明顯不符正规金融平台做法。",
    ),
    _rule(
        "app_download_path", "url", "連結指向 APK／App 下載", 4,
        [
            r"\.(apk|ipa|msi|dmg|exe)\b",
            r"https?://[^\s]*/(download|install|app|apk|android|ios)[^\s]*",
        ],
        "malicious_app",
        ["fake_platform_advisor", "investment", "impersonation_support"],
        "誘導下載非官方應用程式安裝包，是植入木馬與竊取資料的常見手法。",
    ),
    _rule(
        "digit_heavy_domain", "url", "域名夾雜大量數字或異常字串", 3,
        [
            r"\b[a-z0-9-]*\d{5,}[a-z0-9-]*\.(com|net|org|hk|cc|top|xyz|co)\b",
            r"\b[a-z0-9-]{16,}\.(com|net|org|hk|cc|top|xyz|co)\b",
            r"\b[a-z0-9]+-[a-z0-9]+-[a-z0-9]+\.(com|net|org|hk|cc|top|xyz|co)\b",
        ],
        "algorithm_domain",
        ["other"],
        "機器生成式域名（大量數字或隨機字串），是批次註冊詐騙域名的典型形態。",
    ),

    # ---------------- history ----------------
    _rule(
        "known_scam_domain", "history", "命中已知詐騙域名名單", 5,
        [
            r"\b(hk-global-crypto\.top|secure-hkbanks-update\.com|hkma-verify\.hk|icloud-verify-hk\.net|"
            r"hangsbank-secure-login\.com|apple-id-verify\.hk|bonuspoints-hk\.xyz|"
            r"globalprofit-vip\.top|fastcapital-hk\.cc|crypto-return\.icu)\b",
        ],
        "known_indicator",
        ["investment", "impersonation_support", "impersonation_officer"],
        "命中平台已知詐騙域名名單（示範數據）。",
    ),
    _rule(
        "known_scam_number", "history", "命中已知詐騙電話號碼", 5,
        [
            r"(?<!\d)(\+852\s?)?(9123\s?4567|9988\s?7766|9123\s?4567|6677\s?8899)(\d{0,2})(?!\d)",
        ],
        "known_indicator",
        ["impersonation_support", "investment"],
        "命中平台已知詐騙號碼名單（示範數據）。",
    ),
    _rule(
        "known_scam_wallet", "history", "命中已知詐騙收款錢包", 5,
        [
            r"\b(TQLkj3f8mN2pR9xV4bY6cZ1aE5hG7jK9wQ|0x8f3A9c2B7dE1f4A6bC8d0E2f5A7b9C3d1)(?![A-Za-z0-9])",
        ],
        "known_indicator",
        ["investment", "fake_platform_advisor"],
        "命中平台已知詐騙收款錢包名單（示範數據）。",
    ),
    _rule(
        "repeated_scam_pattern", "history", "與歷史已知話術高度吻合", 4,
        [
            r"(老套路|之前(.{0,4})有人(.{0,4})話|同上次一樣|你哋(.{0,4})都係咁)",
            r"(我(.{0,4})睇(.{0,4})新聞|新聞(.{0,4})講過)",
        ],
        "history_match",
        ["other"],
        "與歷史已知詐騙話術高度吻合，代表同一批次或同一組織的活動。",
    ),
    _rule(
        "vip_deposit_unlock", "behavior", "繳費開通／解鎖帳戶", 4,
        [
            r"([開开]通|解[鎖锁]|升[級级]|解除限制|恢[復复])(.{0,4})(VIP|[貴贵][賓宾]|[會会][員员]|[帳帐][戶户]|[賬账][戶户]|[戶户]口|卡)",
            r"(交|付|繳|付)(.{0,4})[0-9０-９]+\s*(按金|押金|保[證证]金|手[續续][費费]|[開开]通[費费]|年[費费])",
            r"(按金|押金|保[證证]金|手[續续][費费]|[開开]通[費费])",
            r"(先(.{0,4})(交|付|交[錢钱])(.{0,4})先(.{0,4})(可以|至|再|就)",
        ],
        "advance_fee",
        ["fake_platform_advisor", "job_task", "loan_credit_card", "investment"],
        "要求先繳付按金、保證金或開通費才可解鎖帳戶，是典型的前置收費式詐騙。",
    ),
    _rule(
        "account_frozen_claim", "behavior", "聲稱帳戶被凍結／停權", 4,
        [
            r"([戶户]口|[賬账][戶户]|[帳帐][戶户]|卡|投[資资])(.{0,6})(被)?([凍冻][結结]|封[鎖锁]|停[權权]|[鎖锁]定|[異异]常|限制)",
            r"([戶户]口|[賬账][戶户]|[帳帐][戶户])(.{0,4})(已(.{0,4})升級|异常|異常)",
            r"(需要|要)(.{0,4})(即刻|立即|[馬马]上)(.{0,4})([驗验][證证]|[確确][認认]|核[實实]|解除)",
            r"(重新|再次)(.{0,4})([驗验][證证]|[確确][認认]|[開开]通|[註注][冊册])",
        ],
        "account_lock",
        ["impersonation_support", "impersonation_officer"],
        "聲稱帳戶被凍結或停權並要求立即驗證，是凍結威脅配合點擊連結的標準組合。",
    ),
    _rule(
        "fake_app_install", "behavior", "誘導安裝非官方應用程式", 5,
        [
            r"(下[載载]|安[裝装])(.{0,8})([個个]|呢[個个])?(.{0,4})(app|[應应]用程式|程式|APK|软件|[軟软]件)",
            r"(唔係(.{0,4})app(.{0,4})store|官方(.{0,4})商店|直接(.{0,4})安裝)",
            r"(apk|\.apk|ipa|安[裝装]包)",
        ],
        "malicious_app",
        ["fake_platform_advisor", "investment", "impersonation_support"],
        "誘導安裝非官方應用程式或直接提供安裝包，是植入木馬以竊取憑證的常見手法。",
    ),
    _rule(
        "crypto_wallet_request", "behavior", "索取加密錢包地址／收款碼", 4,
        [
            r"([錢钱]包地址|收款地址|wallet address|crypto address)",
            r"([轉转]|send|send去|[發发]送)(.{0,6})(usdt|usdc|eth|btc|crypto|加密[貨货][幣币]|[虛虚][擬拟][貨货][幣币])",
            r"(TRC20|ERC20|BEP20)(.{0,8})(地址|[錢钱]包)",
            r"(QR code|二[維维][碼码])(.{0,6})(收款|[轉转][賬账]|付款)",
        ],
        "crypto_payment",
        ["investment", "fake_platform_advisor"],
        "直接索取加密貨幣收款地址，是資金最終流向的關鍵線索。",
    ),
    _rule(
        "telegram_whatsapp_move", "behavior", "引導轉移到其他通訊平台", 4,
        [
            r"(加|轉|移)(.{0,4})(telegram|tg|telegram群|whatsapp|wa|line|wechat|微信|微信|WhatsApp)",
            r"(加)(.{0,2})(v|vx|weixin|微信|薇信|telegram|tg)",
            r"(掃(.{0,4}))(二[維维][碼码]|QR)(.{0,6})(加|入|join)",
            r"(download telegram|搜[尋寻])(.{0,6})([帳帐][號号]|群[組组]|群)",
        ],
        "channel_migration",
        ["investment", "job_task", "escort", "fake_platform_advisor"],
        "要求受害者轉移到加密通訊平台，是為了脫離銀行與電信商的監控視線。",
    ),
    _rule(
        "guaranteed_profit_platform", "linguistic", "宣稱平台穩定盈利／官方認證", 4,
        [
            r"(官方)(.{0,4})([認认][證证]|授[權权]|[監监]管|合[規规])(.{0,4})(平台|[機机][構构]|公司)?",
            r"([證证][監监][會会]|金管局|SFC|HKMA)(.{0,6})([認认][證证]|[監监]管|牌照|批准)",
            r"(持牌|受[監监]管)(.{0,4})(平台|[機机][構构]|投[資资])",
            r"(內部(.{0,4})消息|內幕(.{0,4})消息|老師傅(.{0,4})帶單)",
            r"(跟[單单]|跟操|托管)(.{0,4})([賺赚]|[穩稳][賺赚]|保本)",
        ],
        "false_regulatory_claim",
        ["investment", "fake_platform_advisor"],
        "冒用監管機構認證或宣稱持牌，是投資詐騙建立信任的常見手段。",
    ),
    _rule(
        "shipping_fee_pretext", "behavior", "包裹／清關費 pretext", 4,
        [
            r"(清[關关][費费]|[關关][稅税]|[關关][務务]|[運运][費费]|派送[費费]|包裹[費费]|取件[費费])",
            r"(卡喺|卡住|滞留)(.{0,4})(海[關关]|物流|[倉仓][庫库]|速[遞递])",
            r"(無法派送|派送失敗|需要重新(.{0,4})寄出)",
            r"[0-9０-９]+\s*(蚊|元|塊)\s*(清[關关]|[關关][稅税]|[運运][費费]|派送)",
        ],
        "courier_fee",
        ["impersonation_support"],
        "以包裹清關或派送費為由索取付款，配合假客服熱線使用。",
    ),
    _rule(
        "escalating_emotion", "behavior", "情緒施壓／催促決定", 3,
        [
            r"(求求你|求你|拜託|好急|好離譜|我都好(.{0,4}))(.{0,6})",
            r"(唔好(.{0,4})諗|唔好(.{0,4})拖|快啲決定|唔好(.{0,4})走)",
            r"(最後(.{0,4})機會|今日唔(.{0,4})就(.{0,4})冇)",
        ],
        "emotional_pressure",
        ["guess_who", "investment", "job_task"],
        "以情緒壓力催促即時決定，削弱受害者求助與核實的意願。",
    ),
    _rule(
        "hong_kong_payment_rails", "behavior", "香港本地收款軌道指示", 4,
        [
            # A payment-rail mention only counts when it is tied to an
            # instruction to pay, transfer or remit.  "轉數快" on its own
            # appears in perfectly legitimate bank notifications.
            r"([轉转]|[匯汇]|[打打]|[存存]|[付付]|[交交])(.{0,8})([轉转][數数]快|FPS|八[達达]通|八[達达]咭|wechat pay|alipay|支付[寶宝]|易[辦办]事)",
            r"([用用])(.{0,4})([轉转][數数]快|FPS|八[達达]通)(.{0,4})([過过]|[收收]|[付付]|[轉转])",
            r"(公司)(.{0,4})?([戶户]口|[戶户][號号]|account number)(.{0,4})[:：]",
            r"([匯汇]款到|[轉转]到)(.{0,6})(中[國国]|[內内]地|mainland)",
        ],
        "hk_payment_rail",
        ["investment", "job_task", "loan_credit_card", "fake_platform_advisor"],
        "指示使用本地或跨境支付軌道收款，指示本身即為資金流向線索。",
    ),
]


# --------------------------------------------------------------------------
# Rule engine
# --------------------------------------------------------------------------


class RuleEngine:
    """Apply the rule catalogue to a piece of text.

    Hong Kong fraud material arrives in Traditional Chinese, Simplified
    Chinese, English and code-mixed Cantonese, and the pre-processor
    normalises scripts.  A pattern written in one script would therefore
    silently miss messages written in the other, so every pattern is
    matched against **both** the original text and its Simplified variant.
    """

    def __init__(self, catalogue: list[dict[str, Any]] | None = None) -> None:
        self.catalogue = catalogue if catalogue is not None else RULE_CATALOGUE
        self._compiled: list[tuple[dict[str, Any], list[re.Pattern[str]]]] = []
        for rule in self.catalogue:
            compiled: list[re.Pattern[str]] = []
            for pattern in rule.get("patterns", []):
                try:
                    compiled.append(re.compile(pattern, re.IGNORECASE))
                except re.error:
                    continue
            if compiled:
                self._compiled.append((rule, compiled))

    # -- public API --------------------------------------------------------

    def match(
        self,
        text: str,
        entities: Iterable[dict[str, Any]] | None = None,
    ) -> list[dict[str, Any]]:
        """Return every rule hit with its verbatim evidence."""
        if not text:
            return []
        from .preprocess import to_simplified

        variants = [text]
        simplified = to_simplified(text)
        if simplified and simplified != text:
            variants.append(simplified)

        hits: list[dict[str, Any]] = []
        seen: set[tuple[str, str]] = set()
        for rule, patterns in self._compiled:
            for variant in variants:
                evidence = ""
                match: re.Match[str] | None = None
                for pattern in patterns:
                    match = pattern.search(variant)
                    if match is not None:
                        evidence = match.group(0).strip()
                        if evidence:
                            break
                if match is None or not evidence:
                    continue
                key = (rule["id"], evidence)
                if key in seen:
                    continue
                seen.add(key)
                start = max(0, match.start() - 12)
                end = min(len(variant), match.end() + 12)
                hits.append(
                    {
                        "rule": rule["id"],
                        "evidence": evidence,
                        "span": variant[start:end].strip(),
                        "severity": int(rule.get("severity", 1)),
                        "dimension": rule.get("dimension", "linguistic"),
                        "name_zh": rule.get("name_zh", ""),
                        "explanation_zh": rule.get("explanation_zh", ""),
                        "category": rule.get("category", ""),
                        "typology_hints": list(rule.get("typology_hints", [])),
                    }
                )
                break  # one hit per rule keeps the score stable
        return hits

    def catalogue_view(self) -> list[dict[str, Any]]:
        """A compact, UI-friendly view of the catalogue."""
        return [
            {
                "id": rule["id"],
                "dimension": rule["dimension"],
                "name_zh": rule["name_zh"],
                "severity": rule["severity"],
                "category": rule["category"],
                "explanation_zh": rule["explanation_zh"],
                "typology_hints": list(rule.get("typology_hints", [])),
            }
            for rule in self.catalogue
        ]

    def rules_by_dimension(self) -> dict[str, list[dict[str, Any]]]:
        grouped: dict[str, list[dict[str, Any]]] = {
            "behavior": [],
            "linguistic": [],
            "url": [],
            "history": [],
        }
        for rule in self.catalogue:
            grouped.setdefault(rule["dimension"], []).append(rule)
        return grouped


_ENGINE: RuleEngine | None = None


def get_engine() -> RuleEngine:
    """Process-wide rule engine."""
    global _ENGINE
    if _ENGINE is None:
        _ENGINE = RuleEngine()
    return _ENGINE


def rules_by_dimension() -> dict[str, list[dict[str, Any]]]:
    return get_engine().rules_by_dimension()


__all__ = [
    "RULES_VERSION",
    "RULE_CATALOGUE",
    "RuleEngine",
    "get_engine",
    "rules_by_dimension",
]
