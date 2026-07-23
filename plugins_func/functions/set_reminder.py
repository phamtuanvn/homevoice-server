import re
from config.logger import setup_logging
from plugins_func.register import register_function, ToolType, ActionResponse, Action
from core.handle.reminder import add_reminder

TAG = __name__
logger = setup_logging()

SET_REMINDER_DESC = {
    "type": "function",
    "function": {
        "name": "set_reminder",
        "description": (
            "きめられた じかんに こどもに こえで おしえる（リマインダー）を つくる。"
            "こどもが『よる8じに はみがきって おしえて』『あした あさ7じに おこして』の ように"
            "『じかん』と『なにを』を いったら この どうぐを つかう。"
            "『いま なんじ』の ような ただの しつもんには つかわない。"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "time": {
                    "type": "string",
                    "description": "24じかんの HH:MM。れい：よる8じ→20:00、あさ7じ→07:00、ごご3じはん→15:30",
                },
                "message": {
                    "type": "string",
                    "description": "その じかんに よみあげる みじかい にほんごの メッセージ。れい：はみがきの じかんだよ",
                },
            },
            "required": ["time", "message"],
        },
    },
}


@register_function("set_reminder", SET_REMINDER_DESC, ToolType.SYSTEM_CTL)
def set_reminder(conn, time: str = None, message: str = None):
    """Be dat lich bang giong -> luu per-device. Scheduler (core/handle/reminder.py) se doc dung gio."""
    if not time or not message:
        return ActionResponse(
            Action.REQLLM, "じかんと ないようを おしえてね、と こどもに きく", None
        )

    # Chuan hoa HH:MM
    m = re.match(r"^\s*(\d{1,2})[:：時]\s*(\d{1,2})?\s*$", str(time))
    if m:
        hh = int(m.group(1))
        mm = int(m.group(2)) if m.group(2) else 0
    else:
        m2 = re.match(r"^\s*(\d{1,2})\s*$", str(time))
        if m2:
            hh, mm = int(m2.group(1)), 0
        else:
            return ActionResponse(
                Action.REQLLM, "じかんが わからなかった、と こどもに つたえて もう いちど きく", None
            )
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        return ActionResponse(
            Action.REQLLM, "じかんが おかしいみたい、と こどもに つたえて もう いちど きく", None
        )

    hhmm = f"{hh:02d}:{mm:02d}"
    try:
        add_reminder(conn.device_id, hhmm, message)
    except Exception as e:
        logger.bind(tag=TAG).error(f"set_reminder loi: {e}")
        return ActionResponse(
            Action.REQLLM, "ごめんね、リマインダーを つくれなかった、と こどもに つたえて", None
        )

    # REQLLM: Haiku dien dat loi xac nhan cho be nghe
    return ActionResponse(
        Action.REQLLM,
        f"リマインダーを つくった：まいにち {hhmm} に「{message}」と おしえる。"
        f"この やくそくを こどもに あかるく かくにんして つたえて。",
        None,
    )
