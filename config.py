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
    {"name": "Trump (Truth Social)", "url": "https://www.trumpstruth.org/feed", "weight": 2},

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
]

# ---------------------------------------------------------------------------
# 2. ASSETS TO TRACK (Yahoo Finance tickers)
# ---------------------------------------------------------------------------
# China is measured through US-listed ETFs (FXI, ASHR) plus the Hang Seng index.
US_BROAD = ["SPY", "QQQ"]
CHINA = ["FXI", "ASHR", "^HSI"]
CRYPTO = ["BTC-USD", "ETH-USD"]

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
    {"topic": "Tariffs (escalation)", "weight": 3, "direction": -1, "assets": US_BROAD + CHINA,
     "patterns": [r"\bnew tariffs?\b", r"\braise[sd]? tariffs?\b", r"\bimpos\w* tariffs?\b",
                  r"\btariffs? (?:hike|increase)", r"加徵關稅|加征关税|提高關稅"]},
    {"topic": "Tariffs (relief)", "weight": 3, "direction": +1, "assets": US_BROAD + CHINA,
     "patterns": [r"\btariffs? (?:pause|delay|suspend|cut|relief)", r"\b(?:pause|delay|suspen)\w*(?: (?:on|of|the|all))* tariffs?\b",
                  r"\btrade (?:deal|agreement|truce)\b", r"暫停關稅|贸易协议|貿易協議"]},
    {"topic": "Tariffs (general)", "weight": 1, "direction": 0, "assets": US_BROAD,
     "patterns": [r"\btariffs?\b", r"關稅|关税"]},

    # --- Fed / rates ---
    {"topic": "Fed cut / dovish", "weight": 3, "direction": +1, "assets": US_BROAD + CRYPTO,
     # only an actual decision, not "traders eye a rate cut"
     "patterns": [r"\bfed (?:cuts|lowers)\b", r"\b(?:cuts|lowers) (?:interest )?rates\b", r"降息"]},
    {"topic": "Fed hike / hawkish", "weight": 3, "direction": -1, "assets": US_BROAD + CRYPTO,
     "patterns": [r"\bfed (?:hikes|raises)\b", r"\b(?:hikes|raises) (?:interest )?rates\b", r"加息"]},
    {"topic": "Fed (general)", "weight": 1, "direction": 0, "assets": US_BROAD,
     "patterns": [r"\bfed\b", r"\bpowell\b", r"federal reserve", r"\bFOMC\b", r"\brate (?:cut|hike)s?\b"]},

    # --- Trump talking about markets directly ---
    {"topic": "Trump on markets", "weight": 2, "direction": 0, "assets": US_BROAD,
     "patterns": [r"\bstock market\b", r"\bdow\b", r"\bgreat time to buy\b", r"\bS&P\b", r"\bnasdaq\b"]},

    # --- Musk ---
    {"topic": "Musk / Tesla", "weight": 2, "direction": 0, "assets": ["TSLA"],
     "patterns": [r"\btesla\b", r"\brobotaxi\b", r"\boptimus\b"]},
    {"topic": "Musk / Dogecoin", "weight": 2, "direction": 0, "assets": ["DOGE-USD"],
     "patterns": [r"\bdogecoin\b", r"\bdoge\b(?! department)"]},

    # --- Crypto ---
    {"topic": "Crypto positive", "weight": 3, "direction": +1, "assets": CRYPTO,
     "patterns": [r"\bstrategic bitcoin reserve\b", r"\bbitcoin reserve\b", r"\b(?:etf|ETF) approv\w*",
                  r"\bcrypto bill (?:pass|sign)\w*"]},
    {"topic": "Crypto negative", "weight": 3, "direction": -1, "assets": CRYPTO,
     "patterns": [r"\bcrypto (?:ban|crackdown)\b", r"\bexchange hack\w*\b", r"\bexploit(?:ed)?\b.*\b(?:million|billion)\b"]},
    {"topic": "Crypto (general)", "weight": 1, "direction": 0, "assets": CRYPTO,
     "patterns": [r"\bbitcoin\b", r"\bcrypto\w*\b", r"\bethereum\b", r"比特幣|比特币|加密貨幣"]},

    # --- China policy ---
    {"topic": "China easing / stimulus", "weight": 3, "direction": +1, "assets": CHINA,
     "patterns": [r"降準|降准|降息|刺激|寬鬆|宽松", r"\bstimulus\b", r"\bPBOC (?:cut|eas)\w*", r"\brrr cut\b"]},
    {"topic": "China policy meeting", "weight": 2, "direction": 0, "assets": CHINA,
     "patterns": [r"中央經濟工作會議|中央经济工作会议|政治局|兩會|两会|五年規劃|五年规划",
                  r"central economic work conference", r"\bpolitburo\b", r"\btwo sessions\b"]},
    {"topic": "China regulation (CSRC)", "weight": 1, "direction": 0, "assets": CHINA,
     "patterns": [r"證監會|证监会", r"\bCSRC\b"]},

    # --- Chips / export controls ---
    {"topic": "Chips / export controls", "weight": 2, "direction": 0, "assets": ["NVDA", "QQQ"],
     "patterns": [r"\bexport controls?\b", r"\bchip ban\b", r"\bnvidia\b", r"晶片|芯片"]},
]

# ---------------------------------------------------------------------------
# 4. BEHAVIOUR
# ---------------------------------------------------------------------------
ALERT_THRESHOLD = 3        # item score needed to send an instant Telegram alert
MAX_ALERTS_PER_RUN = 6     # extra items go into the daily digest instead of spamming you
MAX_ITEM_AGE_HOURS = 6     # ignore news older than this
DIGEST_HOUR_HKT = 8        # daily digest at 08:00 Hong Kong time
COST_PER_TRADE = 0.001     # 0.1% assumed round-trip cost (commission + spread + slippage)
