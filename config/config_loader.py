import os
import yaml
from collections.abc import Mapping
from config.manage_api_client import init_service, get_server_config, get_agent_models


def get_project_dir():
    """获取项目根目录"""
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + "/"


def read_config(config_path):
    with open(config_path, "r", encoding="utf-8") as file:
        config = yaml.safe_load(file)
    return config


def load_config():
    """加载配置文件"""
    from core.utils.cache.manager import cache_manager, CacheType

    # 检查缓存
    cached_config = cache_manager.get(CacheType.CONFIG, "main_config")
    if cached_config is not None:
        return cached_config

    default_config_path = get_project_dir() + "config.yaml"
    custom_config_path = get_project_dir() + "data/.config.yaml"

    # 加载默认配置
    default_config = read_config(default_config_path)
    custom_config = read_config(custom_config_path)

    if custom_config.get("manager-api", {}).get("url"):
        config = get_config_from_api(custom_config)
    else:
        # 合并配置
        config = merge_configs(default_config, custom_config)
    # 初始化目录
    ensure_directories(config)

    # Override nhanh tu bien moi truong (dung boi script bat server)
    _apply_env_overrides(config)
    # Ap tinh cach (persona) dang chon
    _apply_active_persona(config)

    # 缓存配置
    cache_manager.set(CacheType.CONFIG, "main_config", config)
    return config


def _apply_env_overrides(config):
    """Override nhanh khi bat server (script start.sh set cac bien nay):
      XZ_ACTIVE_PERSONA=<ten>  -> doi tinh cach (personas)
      XZ_ASR_LANGUAGE=<ma>     -> doi ngon ngu NGHE (ASR): ja/en/zh/ko/yue/auto
      XZ_TTS_SPEAKER=<so>      -> doi giong VOICEVOX
    """
    asr = os.environ.get("XZ_SELECTED_ASR")
    if asr:
        config.setdefault("selected_module", {})["ASR"] = asr
    tts = os.environ.get("XZ_SELECTED_TTS")
    if tts:
        config.setdefault("selected_module", {})["TTS"] = tts
    persona = os.environ.get("XZ_ACTIVE_PERSONA")
    if persona:
        config["active_persona"] = persona
    lang = os.environ.get("XZ_ASR_LANGUAGE")
    if lang:
        sel = (config.get("selected_module") or {}).get("ASR")
        if sel and sel in (config.get("ASR") or {}):
            config["ASR"][sel]["language"] = lang
    spk = os.environ.get("XZ_TTS_SPEAKER")
    if spk:
        sel = (config.get("selected_module") or {}).get("TTS")
        if sel and sel in (config.get("TTS") or {}):
            try:
                config["TTS"][sel]["speaker"] = int(spk)
            except ValueError:
                pass


def _apply_active_persona(config):
    """Chon tinh cach toan cuc: neu co 'active_persona' + 'personas' thi ghi de config["prompt"]
    (va giong TTS neu persona khai bao tts_speaker) bang persona dang chon.
    personas: { <ten>: { prompt: str, tts_speaker?: int } }. Khong chon / khong tim thay -> giu prompt cu.
    """
    name = config.get("active_persona")
    personas = config.get("personas") or {}
    if not name or name not in personas:
        return
    p = personas.get(name) or {}
    if p.get("prompt"):
        config["prompt"] = p["prompt"]
    spk = p.get("tts_speaker")
    if spk is not None:
        sel_tts = (config.get("selected_module") or {}).get("TTS")
        if sel_tts and sel_tts in (config.get("TTS") or {}):
            config["TTS"][sel_tts]["speaker"] = spk


def get_config_from_api(config):
    """从Java API获取配置"""
    # 初始化API客户端
    init_service(config)

    # 获取服务器配置
    config_data = get_server_config()
    if config_data is None:
        raise Exception("Failed to fetch server config from API")

    config_data["read_config_from_api"] = True
    config_data["manager-api"] = {
        "url": config["manager-api"].get("url", ""),
        "secret": config["manager-api"].get("secret", ""),
    }
    # server的配置以本地为准
    if config.get("server"):
        config_data["server"] = {
            "ip": config["server"].get("ip", ""),
            "port": config["server"].get("port", ""),
            "http_port": config["server"].get("http_port", ""),
            "vision_explain": config["server"].get("vision_explain", ""),
            "auth_key": config["server"].get("auth_key", ""),
        }
    return config_data


def get_private_config_from_api(config, device_id, client_id):
    """从Java API获取私有配置"""
    return get_agent_models(device_id, client_id, config["selected_module"])


def ensure_directories(config):
    """确保所有配置路径存在"""
    dirs_to_create = set()
    project_dir = get_project_dir()  # 获取项目根目录
    # 日志文件目录
    log_dir = config.get("log", {}).get("log_dir", "tmp")
    dirs_to_create.add(os.path.join(project_dir, log_dir))

    # ASR/TTS模块输出目录
    for module in ["ASR", "TTS"]:
        if config.get(module) is None:
            continue
        for provider in config.get(module, {}).values():
            output_dir = provider.get("output_dir", "")
            if output_dir:
                dirs_to_create.add(output_dir)

    # 根据selected_module创建模型目录
    selected_modules = config.get("selected_module", {})
    for module_type in ["ASR", "LLM", "TTS"]:
        selected_provider = selected_modules.get(module_type)
        if not selected_provider:
            continue
        if config.get(module) is None:
            continue
        if config.get(selected_provider) is None:
            continue
        provider_config = config.get(module_type, {}).get(selected_provider, {})
        output_dir = provider_config.get("output_dir")
        if output_dir:
            full_model_dir = os.path.join(project_dir, output_dir)
            dirs_to_create.add(full_model_dir)

    # 统一创建目录（保留原data目录创建）
    for dir_path in dirs_to_create:
        try:
            os.makedirs(dir_path, exist_ok=True)
        except PermissionError:
            print(f"警告：无法创建目录 {dir_path}，请检查写入权限")


def merge_configs(default_config, custom_config):
    """
    递归合并配置，custom_config优先级更高

    Args:
        default_config: 默认配置
        custom_config: 用户自定义配置

    Returns:
        合并后的配置
    """
    if not isinstance(default_config, Mapping) or not isinstance(
        custom_config, Mapping
    ):
        return custom_config

    merged = dict(default_config)

    for key, value in custom_config.items():
        if (
            key in merged
            and isinstance(merged[key], Mapping)
            and isinstance(value, Mapping)
        ):
            merged[key] = merge_configs(merged[key], value)
        else:
            merged[key] = value

    return merged
