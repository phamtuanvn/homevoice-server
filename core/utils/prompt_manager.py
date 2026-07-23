"""
系统提示词管理器模块
负责管理和更新系统提示词，包括快速初始化和异步增强功能
"""

import os
import cnlunar
from typing import Dict, Any
from config.logger import setup_logging
from jinja2 import Template

TAG = __name__

# Thu bang TIENG NHAT (ban goc tra ve tieng Trung "星期二" roi nhet vao prompt tieng Nhat).
WEEKDAY_MAP = {
    "Monday": "月曜日",
    "Tuesday": "火曜日",
    "Wednesday": "水曜日",
    "Thursday": "木曜日",
    "Friday": "金曜日",
    "Saturday": "土曜日",
    "Sunday": "日曜日",
}

# WMO weather code -> tieng Nhat cho tre con (Open-Meteo dung bang ma nay).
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

EMOJI_List = [
    "😶",
    "🙂",
    "😆",
    "😂",
    "😔",
    "😠",
    "😭",
    "😍",
    "😳",
    "😲",
    "😱",
    "🤔",
    "😉",
    "😎",
    "😌",
    "🤤",
    "😘",
    "😏",
    "😴",
    "😜",
    "🙄",
]


class PromptManager:
    """系统提示词管理器，负责管理和更新系统提示词"""

    def __init__(self, config: Dict[str, Any], logger=None):
        self.config = config
        self.logger = logger or setup_logging()
        self.base_prompt_template = None
        self.last_update_time = 0

        # 导入全局缓存管理器
        from core.utils.cache.manager import cache_manager, CacheType

        self.cache_manager = cache_manager
        self.CacheType = CacheType

        self._load_base_template()

    def _load_base_template(self):
        """加载基础提示词模板"""
        try:
            template_path = "agent-base-prompt.txt"
            cache_key = f"prompt_template:{template_path}"

            # 先从缓存获取
            cached_template = self.cache_manager.get(self.CacheType.CONFIG, cache_key)
            if cached_template is not None:
                self.base_prompt_template = cached_template
                self.logger.bind(tag=TAG).debug("从缓存加载基础提示词模板")
                return

            # 缓存未命中，从文件读取
            if os.path.exists(template_path):
                with open(template_path, "r", encoding="utf-8") as f:
                    template_content = f.read()

                # 存入缓存（CONFIG类型默认不自动过期，需要手动失效）
                self.cache_manager.set(
                    self.CacheType.CONFIG, cache_key, template_content
                )
                self.base_prompt_template = template_content
                self.logger.bind(tag=TAG).debug("成功加载基础提示词模板并缓存")
            else:
                self.logger.bind(tag=TAG).warning("未找到agent-base-prompt.txt文件")
        except Exception as e:
            self.logger.bind(tag=TAG).error(f"加载提示词模板失败: {e}")

    def get_quick_prompt(self, user_prompt: str, device_id: str = None) -> str:
        """快速获取系统提示词（使用用户配置）"""
        device_cache_key = f"device_prompt:{device_id}"
        cached_device_prompt = self.cache_manager.get(
            self.CacheType.DEVICE_PROMPT, device_cache_key
        )
        if cached_device_prompt is not None:
            self.logger.bind(tag=TAG).debug(f"使用设备 {device_id} 的缓存提示词")
            return cached_device_prompt
        else:
            self.logger.bind(tag=TAG).debug(
                f"设备 {device_id} 无缓存提示词，使用传入的提示词"
            )

        # 使用传入的提示词并缓存（如果有设备ID）
        if device_id:
            device_cache_key = f"device_prompt:{device_id}"
            self.cache_manager.set(self.CacheType.CONFIG, device_cache_key, user_prompt)
            self.logger.bind(tag=TAG).debug(f"设备 {device_id} 的提示词已缓存")

        self.logger.bind(tag=TAG).info(f"使用快速提示词: {user_prompt[:50]}...")
        return user_prompt

    def _get_current_time_info(self) -> tuple:
        """获取当前时间信息"""
        from datetime import datetime

        now = datetime.now()
        current_time = now.strftime("%H:%M")
        today_date = now.strftime("%Y-%m-%d")
        today_weekday = WEEKDAY_MAP[now.strftime("%A")]
        today_lunar = cnlunar.Lunar(now, godType="8char")
        lunar_date = "%s年%s%s\n" % (
            today_lunar.lunarYearCn,
            today_lunar.lunarMonthCn[:-1],
            today_lunar.lunarDayCn,
        )

        return current_time, today_date, today_weekday, lunar_date

    def _get_location_info(self, client_ip: str) -> str:
        """Get location info (city string for the prompt)."""
        try:
            # Try the cache first
            cached_location = self.cache_manager.get(self.CacheType.LOCATION, client_ip)
            if cached_location is not None:
                return cached_location

            # Cache miss: look it up (local build returns empty -> "unknown")
            from core.utils.util import get_ip_info

            ip_info = get_ip_info(client_ip, self.logger)
            city = ip_info.get("city", "unknown")
            location = f"{city}"

            # Store in cache
            self.cache_manager.set(self.CacheType.LOCATION, client_ip, location)
            return location
        except Exception as e:
            self.logger.bind(tag=TAG).error(f"Failed to get location info: {e}")
            return "unknown"

    def _get_weather_config(self) -> dict:
        return (self.config.get("server") or {}).get("weather") or {}

    def _get_weather_info(self, conn, location: str) -> str:
        """Thoi tiet tu Open-Meteo, nhet thang vao prompt.

        KHONG dung plugin get_weather cua ban goc: no goi API thoi tiet Trung Quoc VA tu dinh vi
        qua IP nha minh. O day chi gui TOA DO trong config, khong gui gi khac.
        Nhet vao prompt (thay vi de LLM goi tool) vi qwen3:8b goi tool rat khong dang tin.
        """
        cfg = self._get_weather_config()
        lat, lon = cfg.get("latitude"), cfg.get("longitude")
        if lat is None or lon is None:
            return ""

        try:
            cached_weather = self.cache_manager.get(self.CacheType.WEATHER, location)
            if cached_weather is not None:
                return cached_weather

            import requests

            r = requests.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "current": "temperature_2m,weather_code",
                    "daily": "weather_code,temperature_2m_max,temperature_2m_min",
                    "timezone": cfg.get("timezone", "Asia/Tokyo"),
                    "forecast_days": 2,  # hom nay + NGAY MAI (be hay hoi "あしたの てんき は？")
                },
                timeout=10,
            )
            r.raise_for_status()
            data = r.json()

            cur = data.get("current", {})
            daily = data.get("daily", {})
            now_desc = WMO_JA.get(cur.get("weather_code"), "")
            now_temp = round(cur.get("temperature_2m", 0))

            codes = daily.get("weather_code", [])
            highs = daily.get("temperature_2m_max", [])
            lows = daily.get("temperature_2m_min", [])

            report = (
                f"{location}は いま {now_desc}、{now_temp}ど。"
                f"きょうは {WMO_JA.get(codes[0], '')} で さいこう {round(highs[0])}ど、"
                f"さいてい {round(lows[0])}ど。"
            )
            if len(codes) > 1:
                report += (
                    f" あしたは {WMO_JA.get(codes[1], '')} で さいこう {round(highs[1])}ど、"
                    f"さいてい {round(lows[1])}ど。"
                )
            self.cache_manager.set(self.CacheType.WEATHER, location, report)
            self.logger.bind(tag=TAG).info(f"Thoi tiet (Open-Meteo): {report}")
            return report

        except Exception as e:
            self.logger.bind(tag=TAG).error(f"Lay thoi tiet that bai: {e}")
            return ""

    def update_context_info(self, conn, client_ip: str):
        """同步更新上下文信息"""
        try:
            # Dia diem lay tu config (KHONG dinh vi qua IP nua).
            local_address = self._get_weather_config().get("name", "")
            if local_address:
                self._get_weather_info(conn, local_address)
            self.logger.bind(tag=TAG).info(f"上下文信息更新完成")

        except Exception as e:
            self.logger.bind(tag=TAG).error(f"更新上下文信息失败: {e}")

    def build_enhanced_prompt(
        self, user_prompt: str, device_id: str, client_ip: str = None
    ) -> str:
        """构建增强的系统提示词"""
        if not self.base_prompt_template:
            return user_prompt

        try:
            # 获取最新的时间信息（不缓存）
            current_time, today_date, today_weekday, lunar_date = (
                self._get_current_time_info()
            )

            # Dia diem + thoi tiet: lay tu config (server.weather), khong tra IP.
            local_address = self._get_weather_config().get("name", "")
            weather_info = ""
            if local_address:
                weather_info = (
                    self.cache_manager.get(self.CacheType.WEATHER, local_address) or ""
                )

            # 替换模板变量
            template = Template(self.base_prompt_template)
            enhanced_prompt = template.render(
                base_prompt=user_prompt,
                current_time=current_time,
                today_date=today_date,
                today_weekday=today_weekday,
                lunar_date=lunar_date,
                local_address=local_address,
                weather_info=weather_info,
                emojiList=EMOJI_List,
            )
            device_cache_key = f"device_prompt:{device_id}"
            self.cache_manager.set(
                self.CacheType.DEVICE_PROMPT, device_cache_key, enhanced_prompt
            )
            self.logger.bind(tag=TAG).info(
                f"构建增强提示词成功，长度: {len(enhanced_prompt)}"
            )
            return enhanced_prompt

        except Exception as e:
            self.logger.bind(tag=TAG).error(f"构建增强提示词失败: {e}")
            return user_prompt
