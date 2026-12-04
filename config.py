"""
Everything you may want to edit lives in this file:
which news to watch, which words matter, which assets to track.
"""
from urllib.parse import urlencode

# ---------------------------------------------------------------------------
# 1. NEWS SOURCES (all free, no API key)
# ---------------------------------------------------------------------------

def google_news(query, lang="en"):
    """Build a free Google News RSS search feed. 'when:1d' = last 24 hours."""
    if lang == "zh":
        params = {"q": f"{query} when:1d", "hl": "zh-HK", "gl": "HK", "ceid": "HK:zh-Hant"}
    else:
        params = {"q": f"{query} when:1d", "hl": "en-US", "gl": "US", "ceid": "US:en"}
    return "https://news.google.com/rss/search?" + urlencode(params)


# weight = how much this source boosts an item's score
FEEDS = [
    # Trump's own Truth Social posts, via an independent public archive.
    # The archive polls every few minutes, so expect some delay.
    {"name": "Trump (Truth Social)", "url": "https://www.trumpstruth.org/feed", "weight": 3},

    # US markets & policy
    {"name": "News: Trump tariffs", "url": google_news('Trump tariffs'), "weight": 0},
    {"name": "News: Fed / rates", "url": google_news('"Federal Reserve" OR Powell interest rates'), "weight": 0},
    {"name": "News: US stocks", "url": google_news('"stock market" OR "S&P 500" OR Nasdaq'), "weight": 0},

    # Musk (free route = news coverage of his posts, not the posts themselves)
    {"name": "News: Elon Musk", "url": google_news('"Elon Musk" Tesla OR Dogecoin OR xAI OR SpaceX'), "weight": 0},

    # Crypto
    {"name": "News: Crypto", "url": google_news('bitcoin OR ethereum OR crypto SEC OR ETF OR regulation'), "weight": 0},

    # China policy (Chinese-language search)
    {"name": "新聞: 中國政策", "url": google_news('中央經濟工作會議 OR 政治局會議 OR 國務院常務會議', "zh"), "weight": 1},
    {"name": "新聞: 人行/證監會", "url": google_news('人民銀行 降準 OR 降息 OR 證監會', "zh"), "weight": 0},
    {"name": "News: China economy", "url": google_news('China stimulus OR PBOC OR "Central Economic Work Conference"'), "weight": 0},

    # US economic data
    {"name": "News: US inflation & jobs", "url": google_news('CPI inflation OR "jobs report" OR payrolls OR "unemployment rate"'), "weight": 0},
    # China property
    {"name": "新聞: 內地樓市", "url": google_news('樓市 OR 房地產 OR 房企 OR 萬科 OR 碧桂園', "zh"), "weight": 0},
    # Geopolitics
    {"name": "News: Geopolitics", "url": google_news('Taiwan military OR sanctions China OR Iran OR Israel strike OR "Middle East"'), "weight": 0},
    # Big tech earnings
    {"name": "News: Big tech earnings", "url": google_news('earnings Nvidia OR Apple OR Microsoft OR Tesla OR Alibaba OR Tencent'), "weight": 0},
    # Hong Kong
    {"name": "新聞: 香港市場", "url": google_news('金管局 OR 港股 OR 聯繫匯率 OR HIBOR OR 港元', "zh"), "weight": 0},
    # Oil & gold
    {"name": "News: Oil & gold", "url": google_news('"oil prices" OR OPEC OR "gold price"'), "weight": 0},
    # Japan
    {"name": "News: Japan / BOJ / yen", "url": google_news('"Bank of Japan" OR BOJ OR "yen intervention"'), "weight": 0},
    # Crypto ETFs & stablecoins
    {"name": "News: Crypto ETF & stablecoin", "url": google_news('"bitcoin ETF" flows OR stablecoin regulation'), "weight": 0},
    {"name": "新聞: 穩定幣", "url": google_news('穩定幣 OR 虛擬資產 香港', "zh"), "weight": 0},
]

# ---------------------------------------------------------------------------
# 2. ASSETS TO TRACK (Yahoo Finance tickers)
# ---------------------------------------------------------------------------
# China is measured through US-listed ETFs (FXI, ASHR) plus the Hang Seng index.
US_BROAD = ["SPY", "QQQ"]
CHINA = ["FXI", "ASHR", "^HSI"]
CRYPTO = ["BTC-USD", "ETH-USD"]
OIL, GOLD = "CL=F", "GC=F"
JAPAN = ["JPY=X", "^N225"]          # USD/JPY and the Nikkei 225

# Big tech for earnings rules: (regex for the company name, ticker)
BIG_TECH = [
    (r"\bnvidia\b", "NVDA"),
    (r"\bapple\b", "AAPL"),
    (r"\bmicrosoft\b", "MSFT"),
    (r"\btesla\b", "TSLA"),
    (r"\btencent\b|騰訊|腾讯", "0700.HK"),
    (r"\balibaba\b|阿里巴巴", "BABA"),
]
_EARN = r"(?:earnings|results|revenue|quarter|guidance|業績|财报|財報)"
_BEAT = r"(?:beats?|tops?|exceeds?|raises? (?:its |full-year )?(?:guidance|forecast|outlook)|record revenue|勝預期|超預期|超预期)"
_MISS = r"(?:miss(?:es|ed)?|falls? short|cuts? (?:its )?(?:guidance|forecast|outlook)|warns|遜預期|逊预期|不及預期)"

# ---------------------------------------------------------------------------
# 3. KEYWORD RULES
# ---------------------------------------------------------------------------
# patterns:  regular expressions, case-insensitive (Chinese works too)
# weight:    how important a match is
# assets:    which prices to log when it fires
# direction: +1 = rule expects price UP, -1 = DOWN, 0 = unclear (just measure the move)
#
# Keyword rules are crude. "Tariff" alone can mean good or bad news,
# so it is direction 0. Only clear phrases get a direction.
RULES = [
    # --- Trade / tariffs ---
    {"topic": "Tariffs (escalation)", "weight": 4, "direction": -1, "assets": US_BROAD + CHINA,
     "patterns": [r"\bnew tariffs?\b", r"\braise[sd]? tariffs?\b", r"\bimpos\w* tariffs?\b",
                  r"\btariffs? (?:hike|increase)", r"加徵關稅|加征关税|提高關稅"]},
    {"topic": "Tariffs (relief)", "weight": 4, "direction": +1, "assets": US_BROAD + CHINA,
     "patterns": [r"\btariffs? (?:pause|delay|suspend|cut|relief)", r"\b(?:pause|delay|suspen)\w*(?: (?:on|of|the|all))* tariffs?\b",
                  r"\btrade (?:deal|agreement|truce)\b", r"暫停關稅|贸易协议|貿易協議"]},
    {"topic": "Tariffs (general)", "weight": 1, "direction": 0, "assets": US_BROAD,
     "patterns": [r"\btariffs?\b", r"關稅|关税"]},

    # --- Fed / rates ---
    {"topic": "Fed cut / dovish", "weight": 4, "direction": +1, "assets": US_BROAD + CRYPTO,
     # only an actual decision, not "traders eye a rate cut"
     "patterns": [r"\bfed (?:cuts|lowers)\b", r"(?is)^(?=.*\b(?:fed|federal reserve|fomc|powell)\b)(?=.*\b(?:cuts|lowers) (?:interest )?rates\b)",
                  r"(?:美聯儲|聯儲局|美联储)[^。]*降息"]},
    {"topic": "Fed hike / hawkish", "weight": 4, "direction": -1, "assets": US_BROAD + CRYPTO,
     "patterns": [r"\bfed (?:hikes|raises)\b", r"(?is)^(?=.*\b(?:fed|federal reserve|fomc|powell)\b)(?=.*\b(?:hikes|raises) (?:interest )?rates\b)",
                  r"(?:美聯儲|聯儲局|美联储)[^。]*加息"]},
    {"topic": "Fed (general)", "weight": 1, "direction": 0, "assets": US_BROAD,
     "patterns": [r"\bfed\b", r"\bpowell\b", r"federal reserve", r"\bFOMC\b", r"\brate (?:cut|hike)s?\b"]},

    # --- Stock market mentions: 1 point (matters inside Trump's own posts, which start at 3) ---
    {"topic": "Stock market mention", "weight": 1, "direction": 0, "assets": US_BROAD,
     "patterns": [r"\bstock market\b", r"\bdow\b", r"\bgreat time to buy\b", r"\bS&P\b", r"\bnasdaq\b"]},

    # --- Musk ---
    {"topic": "Musk / Tesla", "weight": 2, "direction": 0, "assets": ["TSLA"],
     "patterns": [r"\btesla\b", r"\brobotaxi\b", r"\boptimus\b"]},
    {"topic": "Musk / Dogecoin", "weight": 2, "direction": 0, "assets": ["DOGE-USD"],
     "patterns": [r"\bdogecoin\b", r"\bdoge\b(?! department)"]},

    # --- Crypto ---
    {"topic": "Crypto positive", "weight": 4, "direction": +1, "assets": CRYPTO,
     "patterns": [r"\bstrategic bitcoin reserve\b", r"\bbitcoin reserve\b", r"\b(?:etf|ETF) approv\w*",
                  r"\bcrypto bill (?:pass|sign)\w*"]},
    {"topic": "Crypto negative", "weight": 4, "direction": -1, "assets": CRYPTO,
     "patterns": [r"\bcrypto (?:ban|crackdown)\b", r"\bexchange hack\w*\b", r"\bexploit(?:ed)?\b.*\b(?:million|billion)\b"]},
    {"topic": "Crypto (general)", "weight": 1, "direction": 0, "assets": CRYPTO,
     "patterns": [r"\bbitcoin\b", r"\bcrypto\w*\b", r"\bethereum\b", r"比特幣|比特币|加密貨幣"]},

    # --- China policy ---
    {"topic": "China easing / stimulus", "weight": 4, "direction": +1, "assets": CHINA,
     "patterns": [r"(?s)^(?!.*(?:美聯儲|聯儲局|美联储|歐洲央行|日本央行|日銀)).*(?:降準|降准|降息|刺激|寬鬆|宽松)", r"\bstimulus\b", r"\bPBOC (?:cut|eas)\w*", r"\brrr cut\b"]},
    {"topic": "China policy meeting", "weight": 3, "direction": 0, "assets": CHINA,
     "patterns": [r"中央經濟工作會議|中央经济工作会议|政治局|兩會|两会|五年規劃|五年规划",
                  r"central economic work conference", r"\bpolitburo\b", r"\btwo sessions\b"]},
    {"topic": "China regulation (CSRC)", "weight": 1, "direction": 0, "assets": CHINA,
     "patterns": [r"證監會|证监会", r"\bCSRC\b"]},

    # --- Chips / export controls ---
    {"topic": "Chips / export controls", "weight": 2, "direction": 0, "assets": ["NVDA", "QQQ"],
     "patterns": [r"\bexport controls?\b", r"\bchip ban\b", r"\bnvidia\b", r"晶片|芯片"]},

    # --- 1. US economic data ---
    {"topic": "US inflation hot", "weight": 4, "direction": -1, "assets": US_BROAD + CRYPTO,
     # US context required ("Thai inflation slows" must not count)
     "patterns": [r"(?s)^(?=.*\b(?:US|U\.S\.|United States|America\w*|Fed|Federal Reserve|Wall Street)\b).*(?:hotter[- ]than[- ]expected|\binflation (?:accelerat|jump|surg|heat|spik)\w*|\bCPI (?:beats?|tops|exceeds|jumps|surges)\b)"]},
    {"topic": "US inflation cool", "weight": 4, "direction": +1, "assets": US_BROAD + CRYPTO,
     "patterns": [r"(?s)^(?=.*\b(?:US|U\.S\.|United States|America\w*|Fed|Federal Reserve|Wall Street)\b).*(?:cooler[- ]than[- ]expected|\binflation (?:cool|eas|slow)\w*|\bCPI (?:miss(?:es)?|falls|cools|eases)\b)"]},
    {"topic": "US jobs surprise", "weight": 4, "direction": 0, "assets": US_BROAD,
     "patterns": [r"(?s)^(?=.*\b(?:US|U\.S\.|United States|America\w*|Fed|Federal Reserve|Wall Street)\b).*(?:\bpayrolls? (?:surge|plunge|beat|miss|tumble|soar)\w*|\bjobs (?:shock|surprise)\b|\bunemployment (?:rate )?(?:jumps|surges|rises to)\b)"]},
    {"topic": "US data (general)", "weight": 2, "direction": 0, "assets": US_BROAD,
     "patterns": [r"\bCPI\b", r"\bPCE\b", r"\b(?:non-?farm )?payrolls\b", r"\bjobs report\b", r"\bunemployment rate\b"]},

    # --- 2. China property ---
    {"topic": "China property stress", "weight": 4, "direction": -1, "assets": CHINA,
     "patterns": [r"(?:萬科|万科|碧桂園|碧桂园|恒大|房企|developer)[^。.]*(?:違約|违约|default|債務重組|债务重组|清盤|清盘|liquidat)",
                  r"(?:違約|违约|default|清盤|清盘|liquidat)\w*[^。.]*(?:萬科|万科|碧桂園|碧桂园|恒大|房企|developer)"]},
    {"topic": "China property support", "weight": 4, "direction": +1, "assets": CHINA,
     "patterns": [r"救市|放寬限購|放宽限购|取消限購|取消限购|房貸利率下調|房贷利率下调",
                  r"\bproperty (?:support|rescue|stimulus)\b"]},
    {"topic": "China property (general)", "weight": 2, "direction": 0, "assets": CHINA,
     "patterns": [r"樓市|楼市|房地產|房地产|房企|萬科|万科|碧桂園|碧桂园|恒大",
                  r"\bchina(?:'s)? property\b", r"\bproperty (?:market|sector|developers?)\b"]},

    # --- 3. Geopolitics (oil and gold usually rise, stocks fall, so direction 0) ---
    {"topic": "Geopolitics escalation", "weight": 4, "direction": 0, "assets": ["SPY", "^HSI", OIL, GOLD],
     "patterns": [r"\bmilitary drills?\b", r"\bblockade\b", r"\binvasion\b", r"\bmissile (?:strike|attack|launch)\w*",
                  r"\bairstrikes?\b", r"\b(?:declares?|declaration of|outbreak of) war\b", r"軍演|军演|封鎖|封锁|導彈|导弹|空襲|空袭"]},
    {"topic": "New sanctions / entity list", "weight": 4, "direction": 0, "assets": CHINA + ["SPY"],
     "patterns": [r"\bentity list\b", r"\b(?:new|fresh|sweeping|expanded) sanctions\b", r"實體清單|实体清单|新制裁|加碼制裁"]},
    {"topic": "Sanctions (general)", "weight": 2, "direction": 0, "assets": CHINA + ["SPY"],
     "patterns": [r"\bsanctions?\b", r"制裁"]},
    {"topic": "Geopolitics (general)", "weight": 2, "direction": 0, "assets": [OIL, GOLD],
     "patterns": [r"\btaiwan\b", r"\biran\b", r"\bisrael\b", r"\bmiddle east\b", r"台海|台灣|台湾"]},

    # --- 5/6. Hong Kong (HKD peg, HIBOR, HKMA) ---
    {"topic": "HK dollar / HIBOR stress", "weight": 4, "direction": 0, "assets": ["^HSI"],
     "patterns": [r"HIBOR[^。.]*(?:飆|飙|急升|急跌|surge|spike|jump|plunge)", r"弱方兌換保證|弱方兑换保证|強方兌換保證",
                  r"weak-side convertibility", r"\bpeg (?:under pressure|pressure)\b",
                  r"金管局[^。]*(?:入市|承接|買入港元|沽出港元)"]},
    {"topic": "HK markets (general)", "weight": 2, "direction": 0, "assets": ["^HSI"],
     "patterns": [r"金管局|\bHKMA\b|港股|恒指|恒生指數|恒生指数|\bHIBOR\b|聯繫匯率|联系汇率|新股上市"]},

    # --- 7. Oil & gold ---
    {"topic": "OPEC surprise", "weight": 4, "direction": 0, "assets": [OIL],
     "patterns": [r"\b(?:surprise|deep|extra|additional) (?:output|production|oil) cuts?\b", r"\bOPEC\+?[^.]*\b(?:surprise|shock)\w*"]},
    {"topic": "OPEC / oil supply", "weight": 3, "direction": 0, "assets": [OIL],
     "patterns": [r"\bOPEC\+?\b", r"\b(?:output|production) cuts?\b", r"減產|减产"]},
    {"topic": "Gold record", "weight": 3, "direction": 0, "assets": [GOLD],
     "patterns": [r"\bgold (?:hits|sets|surges to|climbs to)?\s*(?:a )?(?:fresh |new )?record\b", r"金價[^。]*(?:新高|紀錄|纪录)"]},
    {"topic": "Oil & gold (general)", "weight": 1, "direction": 0, "assets": [OIL, GOLD],
     "patterns": [r"\boil prices?\b", r"\bbrent\b", r"\bgold prices?\b", r"油價|油价|金價|金价"]},

    # --- 7. Japan / BOJ / yen ---
    {"topic": "BOJ hike", "weight": 4, "direction": -1, "assets": ["^N225"],
     "patterns": [r"\bBOJ (?:raises|hikes)\b", r"\bBank of Japan (?:raises|hikes)\b", r"日銀[^。]*加息|日本央行[^。]*加息"]},
    {"topic": "Yen intervention", "weight": 4, "direction": 0, "assets": JAPAN,
     "patterns": [r"\byen intervention\b", r"\bintervene\w*[^.]*\byen\b", r"干預[^。]*日圓|干预[^。]*日元"]},
    {"topic": "Japan (general)", "weight": 1, "direction": 0, "assets": JAPAN,
     "patterns": [r"\bBOJ\b", r"\bBank of Japan\b", r"\byen\b", r"日圓|日元|日銀"]},

    # --- 7. Crypto ETFs & stablecoins ---
    {"topic": "Crypto ETF flows", "weight": 2, "direction": 0, "assets": CRYPTO,
     "patterns": [r"\bETFs? (?:inflows?|outflows?)\b", r"\b(?:inflows?|outflows?)\b[^.]*\b(?:bitcoin|ether\w*) ETFs?\b"]},
    {"topic": "Stablecoin rules", "weight": 3, "direction": 0, "assets": CRYPTO,
     "patterns": [r"\bstablecoin (?:bill|law|act|rules?|regulation|licen[cs]e)\w*", r"穩定幣|稳定币", r"\bGENIUS Act\b"]},
]

# --- 4. Big tech earnings: generated from BIG_TECH (beat = UP, miss = DOWN) ---
for _co, _tk in BIG_TECH:
    RULES += [
        {"topic": f"Earnings beat: {_tk}", "weight": 4, "direction": +1, "assets": [_tk],
         "patterns": [rf"(?is)^(?=.*(?:{_co}))(?=.*{_EARN})(?=.*{_BEAT})"]},
        {"topic": f"Earnings miss: {_tk}", "weight": 4, "direction": -1, "assets": [_tk],
         "patterns": [rf"(?is)^(?=.*(?:{_co}))(?=.*{_EARN})(?=.*{_MISS})"]},
        {"topic": f"Earnings news: {_tk}", "weight": 2, "direction": 0, "assets": [_tk],
         "patterns": [rf"(?is)^(?=.*(?:{_co}))(?=.*{_EARN})"]},
    ]

# ---------------------------------------------------------------------------
# 3b. PRICE-MOVE ALERTS (no news needed: fires on big moves)
# ---------------------------------------------------------------------------
# "1h" = move over the last hour, "1d" = move vs previous close,
# "1d_abs" = absolute change (used for bond yields, in percentage points).
PRICE_WATCH = [
    ("BTC-USD", "Bitcoin", {"1h": 0.04, "1d": 0.07}),
    ("ETH-USD", "Ethereum", {"1h": 0.05, "1d": 0.09}),
    ("SPY", "S&P 500 (SPY)", {"1d": 0.02}),
    ("QQQ", "Nasdaq 100 (QQQ)", {"1d": 0.025}),
    ("^HSI", "Hang Seng", {"1d": 0.02}),
    ("ASHR", "China A-shares (ASHR)", {"1d": 0.025}),
    ("^N225", "Nikkei 225", {"1d": 0.025}),
    ("TSLA", "Tesla", {"1d": 0.06}),
    ("NVDA", "Nvidia", {"1d": 0.06}),
    (OIL, "Oil (WTI)", {"1d": 0.04}),
    (GOLD, "Gold", {"1d": 0.02}),
    ("^TNX", "US 10-year yield", {"1d_abs": 0.10}),
    ("DX-Y.NYB", "US dollar index", {"1d": 0.008}),
    ("JPY=X", "USD/JPY", {"1d": 0.012}),
]

# ---------------------------------------------------------------------------
# 3c. ECONOMIC CALENDAR (Forex Factory's free weekly feed)
# ---------------------------------------------------------------------------
CALENDAR_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
CALENDAR_CURRENCIES = ["USD", "CNY", "JPY"]
CALENDAR_IMPACT = ["High"]
CALENDAR_HEADS_UP_MINUTES = 60     # Telegram heads-up this long before a high-impact release

# ---------------------------------------------------------------------------
# 4. BEHAVIOUR
# ---------------------------------------------------------------------------
ALERT_THRESHOLD = 4        # item score needed to send an instant Telegram alert
MAX_ALERTS_PER_RUN = 6     # extra items go into the daily digest instead of spamming you
MAX_ITEM_AGE_HOURS = 6     # ignore news older than this
DIGEST_HOUR_HKT = 8        # daily digest at 08:00 Hong Kong time
COST_PER_TRADE = 0.001     # 0.1% assumed round-trip cost (commission + spread + slippage)
