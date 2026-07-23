from datetime import datetime
import cnlunar
from plugins_func.register import register_function, ToolType, ActionResponse, Action

get_lunar_function_desc = {
    "type": "function",
    "function": {
        "name": "get_lunar",
        "description": (
            "For lunar calendar and almanac information on a specific date. "
            "The user can specify what to query, e.g.: lunar date, Heavenly Stems and Earthly Branches, solar terms, zodiac, star sign, Bazi (Four Pillars), auspicious/inauspicious activities, etc. "
            "If nothing is specified, defaults to the sexagenary year and lunar date. "
            "For basic queries like 'what's today's lunar date', use the info already in context instead of calling this tool."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "date": {
                    "type": "string",
                    "description": "The date to query, in YYYY-MM-DD format, e.g. 2024-01-01. If not provided, the current date is used",
                },
                "query": {
                    "type": "string",
                    "description": "What to query, e.g. lunar date, Heavenly Stems and Earthly Branches, holidays, solar terms, zodiac, star sign, Bazi, auspicious/inauspicious activities, etc.",
                },
            },
            "required": [],
        },
    },
}


@register_function("get_lunar", get_lunar_function_desc, ToolType.WAIT)
def get_lunar(date=None, query=None):
    """
    Gets the current lunar calendar date, plus almanac info like Heavenly Stems/Earthly
    Branches, solar terms, zodiac, star sign, Bazi, and auspicious/inauspicious activities
    """
    from core.utils.cache.manager import cache_manager, CacheType

    # If a date parameter is provided, use it; otherwise use the current date
    if date:
        try:
            now = datetime.strptime(date, "%Y-%m-%d")
        except ValueError:
            return ActionResponse(
                Action.REQLLM,
                f"Invalid date format, please use YYYY-MM-DD, e.g.: 2024-01-01",
                None,
            )
    else:
        now = datetime.now()

    current_date = now.strftime("%Y-%m-%d")

    # If query is None, use the default text
    if query is None:
        query = "default query: sexagenary year and lunar date"

    # Try to get lunar info from the cache
    lunar_cache_key = f"lunar_info_{current_date}"
    cached_lunar_info = cache_manager.get(CacheType.LUNAR, lunar_cache_key)
    if cached_lunar_info:
        return ActionResponse(Action.REQLLM, cached_lunar_info, None)

    response_text = f"Respond to the user's query using the following info, providing information related to {query}:\n"

    lunar = cnlunar.Lunar(now, godType="8char")
    response_text += (
        "Lunar calendar info:\n"
        "%s year %s %s\n" % (lunar.lunarYearCn, lunar.lunarMonthCn[:-1], lunar.lunarDayCn)
        + "Sexagenary: year %s, month %s, day %s\n" % (lunar.year8Char, lunar.month8Char, lunar.day8Char)
        + "Zodiac: %s\n" % (lunar.chineseYearZodiac)
        + "Bazi (Four Pillars): %s\n"
        % (
            " ".join(
                [lunar.year8Char, lunar.month8Char, lunar.day8Char, lunar.twohour8Char]
            )
        )
        + "Today's holidays: %s\n"
        % (
            ",".join(
                filter(
                    None,
                    (
                        lunar.get_legalHolidays(),
                        lunar.get_otherHolidays(),
                        lunar.get_otherLunarHolidays(),
                    ),
                )
            )
        )
        + "Today's solar term: %s\n" % (lunar.todaySolarTerms)
        + "Next solar term: %s on %s-%s-%s\n"
        % (
            lunar.nextSolarTerm,
            lunar.nextSolarTermYear,
            lunar.nextSolarTermDate[0],
            lunar.nextSolarTermDate[1],
        )
        + "This year's solar terms: %s\n"
        % (
            ", ".join(
                [
                    f"{term}({date[0]}/{date[1]})"
                    for term, date in lunar.thisYearSolarTermsDic.items()
                ]
            )
        )
        + "Zodiac clash: %s\n" % (lunar.chineseZodiacClash)
        + "Star sign: %s\n" % (lunar.starZodiac)
        + "Na Yin: %s\n" % lunar.get_nayin()
        + "Peng Zu's Taboos: %s\n" % (lunar.get_pengTaboo(delimit=", "))
        + "Day officer: %s in charge\n" % lunar.get_today12DayOfficer()[0]
        + "Day deity: %s (%s)\n"
        % (lunar.get_today12DayOfficer()[1], lunar.get_today12DayOfficer()[2])
        + "28 Lunar Mansions: %s\n" % lunar.get_the28Stars()
        + "Auspicious directions: %s\n" % " ".join(lunar.get_luckyGodsDirection())
        + "Today's Fetal God position: %s\n" % lunar.get_fetalGod()
        + "Favorable: %s\n" % ", ".join(lunar.goodThing[:10])
        + "Unfavorable: %s\n" % ", ".join(lunar.badThing[:10])
        + "(By default, returns the sexagenary year and lunar date; only returns today's favorable/unfavorable activities when specifically asked)"
    )

    # Cache the lunar info
    cache_manager.set(CacheType.LUNAR, lunar_cache_key, response_text)

    return ActionResponse(Action.REQLLM, response_text, None)
