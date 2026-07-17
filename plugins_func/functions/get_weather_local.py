import requests
from config.logger import setup_logging
from plugins_func.register import register_function, ToolType, ActionResponse, Action

TAG = __name__
logger = setup_logging()

# WMO weather code -> tieng Nhat (Open-Meteo dung bang ma nay)
WMO_JA = {
    0: "はれ", 1: "だいたい はれ", 2: "くもり ときどき はれ", 3: "くもり",
    45: "きり", 48: "きり",
    51: "こさめ", 53: "こさめ", 55: "こさめ",
    56: "つめたい こさめ", 57: "つめたい こさめ",
    61: "あめ", 63: "あめ", 65: "つよい あめ",
    66: "つめたい あめ", 67: "つめたい あめ",
    71: "ゆき", 73: "ゆき", 75: "つよい ゆき", 77: "こゆき",
    80: "にわかあめ", 81: "にわかあめ", 82: "つよい にわかあめ",
    85: "にわかゆき", 86: "にわかゆき",
    95: "かみなり", 96: "かみなり", 99: "かみなり",
}

GET_WEATHER_LOCAL_DESC = {
    "type": "function",
    "function": {
        "name": "get_weather_local",
        "description": (
            "ある ばしょの てんき（きょう と あした）を しらべる。"
            "ユーザーが ばしょの なまえを いったら（れい：おおさか、きょうと、Osaka、Paris）、"
            "その なまえを location に いれて この どうぐを つかう。"
            "『いまいる ところ』や『きょうの てんき』の ように ばしょを いわない ときは、"
            "システムプロンプトの てんき じょうほうを つかう（この どうぐは よばない）。"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "location": {
                    "type": "string",
                    "description": (
                        "ばしょの なまえを かならず ローマ字 か えいごで いれる。"
                        "れい：おおさか→Osaka、きょうと→Kyoto、とうきょう→Tokyo、"
                        "ほっかいどう→Sapporo、パリ→Paris。かんじや ひらがなは つかわない。"
                    ),
                },
            },
            "required": ["location"],
        },
    },
}


def _geocode(name):
    """Ten dia diem -> (lat, lon, ten_chuan). Dung Open-Meteo geocoding (mien phi, khong key)."""
    r = requests.get(
        "https://geocoding-api.open-meteo.com/v1/search",
        params={"name": name, "count": 1, "language": "ja"},
        timeout=10,
    )
    r.raise_for_status()
    results = r.json().get("results") or []
    if not results:
        return None
    g = results[0]
    return g["latitude"], g["longitude"], g.get("name", name)


def _forecast(lat, lon):
    r = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": lat,
            "longitude": lon,
            "current": "temperature_2m,weather_code",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min",
            "timezone": "auto",
            "forecast_days": 2,
        },
        timeout=10,
    )
    r.raise_for_status()
    return r.json()


@register_function("get_weather_local", GET_WEATHER_LOCAL_DESC, ToolType.SYSTEM_CTL)
def get_weather_local(conn, location: str = None):
    """Thoi tiet cho mot dia diem bat ky (geocode + Open-Meteo). Tra du kien -> Haiku dien dat lai."""
    try:
        # Khong co dia diem -> dung mac dinh trong config (server.weather)
        if not location:
            cfg = (conn.config.get("server") or {}).get("weather") or {}
            lat, lon, place = cfg.get("latitude"), cfg.get("longitude"), cfg.get("name", "")
            if lat is None:
                return ActionResponse(Action.REQLLM, "ばしょが わからないよ", None)
        else:
            geo = _geocode(location)
            if not geo:
                return ActionResponse(
                    Action.REQLLM,
                    f"「{location}」という ばしょが みつからなかったよ。",
                    None,
                )
            lat, lon, place = geo

        data = _forecast(lat, lon)
        cur = data.get("current", {})
        daily = data.get("daily", {})
        codes = daily.get("weather_code", [])
        highs = daily.get("temperature_2m_max", [])
        lows = daily.get("temperature_2m_min", [])

        now_desc = WMO_JA.get(cur.get("weather_code"), "")
        now_temp = round(cur.get("temperature_2m", 0))
        report = (
            f"{place}の てんき。いま {now_desc}、{now_temp}ど。"
            f"きょうは {WMO_JA.get(codes[0], '')} で さいこう {round(highs[0])}ど、"
            f"さいてい {round(lows[0])}ど。"
        )
        if len(codes) > 1:
            report += (
                f" あしたは {WMO_JA.get(codes[1], '')} で さいこう {round(highs[1])}ど、"
                f"さいてい {round(lows[1])}ど。"
            )
        logger.bind(tag=TAG).info(f"get_weather_local({location}): {report}")
        # REQLLM: dua du kien nay ve cho LLM dien dat lai cho be nghe
        return ActionResponse(Action.REQLLM, report, None)

    except Exception as e:
        logger.bind(tag=TAG).error(f"get_weather_local loi: {e}")
        return ActionResponse(
            Action.REQLLM, "ごめんね、いま てんきを しらべられないの。", None
        )
