"""Nhac lich (phuong an B): scheduler chay theo connection, toi gio thi server chu dong
doc cau nhac xuong board (khi board dang mo ket noi + ranh).

Lich = fixed (config server.reminders.schedule, bo me khai) + dynamic (be dat bang giong,
tool set_reminder, luu per-device o data/reminders_dynamic.json).

⚠️ De nhac dung gio BAT KY, board phai GIU KET NOI MO khi ranh (can sua firmware +
bat reminders.keep_alive). Chua sua firmware thi chi nhac duoc khi board dang ket noi.
"""

import asyncio
import json
import os
from datetime import datetime

from config.logger import setup_logging
from core.handle.sendAudioHandle import sendAudioMessage, send_tts_message
from core.providers.tts.dto.dto import SentenceType

TAG = __name__
logger = setup_logging()

DYNAMIC_STORE = "data/reminders_dynamic.json"  # {device_id: [{"time": "HH:MM", "message": str}]}


def _load_dynamic():
    try:
        with open(DYNAMIC_STORE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_dynamic(data):
    os.makedirs(os.path.dirname(DYNAMIC_STORE), exist_ok=True)
    tmp = DYNAMIC_STORE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, DYNAMIC_STORE)


def add_reminder(device_id, time_str, message):
    """Them lich dat bang giong (goi tu tool set_reminder)."""
    data = _load_dynamic()
    data.setdefault(device_id, []).append({"time": time_str, "message": message})
    _save_dynamic(data)
    logger.bind(tag=TAG).info(f"add_reminder [{device_id}] {time_str} {message}")


def list_reminders(conn):
    """Gop lich fixed (config) + dynamic (per-device).
    Moi item: {time, message?, llm_prompt?, id}. Co 'llm_prompt' thi LLM tu sinh cau (tuoi moi,
    vd chao buoi sang + cau do); khong thi doc 'message' co dinh."""
    out = []
    rc = (conn.config.get("reminders") or {})
    for i, it in enumerate(rc.get("schedule") or []):
        if it.get("time") and (it.get("message") or it.get("llm_prompt")):
            out.append({"time": it["time"], "message": it.get("message"),
                        "llm_prompt": it.get("llm_prompt"), "id": f"fixed:{i}"})
    for i, it in enumerate(_load_dynamic().get(getattr(conn, "device_id", ""), [])):
        if it.get("time") and it.get("message"):
            out.append({"time": it["time"], "message": it["message"],
                        "llm_prompt": None, "id": f"dyn:{i}"})
    return out


def _board_busy(conn):
    """Board dang noi/nghe (dang co hoi thoai) -> khong cat ngang de doc nhac."""
    tts = getattr(conn, "tts", None)
    if tts is None:
        return True  # chua san sang
    try:
        if tts.tts_text_queue.qsize() > 0 or tts.tts_audio_queue.qsize() > 0:
            return True
    except Exception:
        pass
    return False


async def _speak(conn, text):
    """Server chu dong doc mot cau xuong board.

    PHAI gui tts "start" truoc: no day board tu idle/listening -> Speaking (application.cc).
    Neu chi goi sendAudioMessage (chi co sentence_start) thi board dang ranh se BO QUA audio
    -> reminder gui di nhung board khong ke. Day la ly do lan test 06:40 "khong thay gi".
    """
    opus = await asyncio.to_thread(conn.tts.to_tts, text)
    if not opus:
        logger.bind(tag=TAG).warning(f"reminder TTS rong: {text}")
        return
    conn.client_abort = False
    conn.client_is_speaking = True
    conn.llm_finish_task = True            # de SentenceType.LAST gui "stop" -> board ve idle
    conn.tts.tts_audio_first_sentence = True
    await send_tts_message(conn, "start")  # idle/listening -> Speaking
    await sendAudioMessage(conn, SentenceType.FIRST, opus, text)
    await sendAudioMessage(conn, SentenceType.LAST, [], None)


async def _llm_say(conn, instruction):
    """Sinh mot cau noi CHU DONG bang LLM (theo persona cua bot) roi tra ve text.
    Dung cho muc lich co 'llm_prompt' -> cau chao/cau do tuoi moi moi ngay, khong lap cung.
    Khong dung dialogue chinh (khong lam ban lich su hoi thoai voi be)."""
    system = getattr(conn, "prompt", None) or (conn.config.get("prompt") or "")
    dialogue = [
        {"role": "system", "content": system},
        {"role": "user", "content": instruction},
    ]

    def _gen():
        return "".join(t for t in conn.llm.response("proactive", dialogue) if t)

    try:
        return (await asyncio.to_thread(_gen)).strip()
    except Exception as e:
        logger.bind(tag=TAG).error(f"_llm_say loi: {e}")
        return ""


async def reminder_scheduler(conn):
    """Task theo connection: moi <interval> giay kiem, tot gio + board ranh thi doc nhac."""
    rc = (conn.config.get("reminders") or {})
    interval = int(rc.get("check_interval", 30))
    if not rc.get("schedule") and not _load_dynamic().get(getattr(conn, "device_id", "")):
        # van chay (be co the dat bang giong giua chung) nhung log nhe
        logger.bind(tag=TAG).info("reminder: chua co lich nao, scheduler van chay cho set_reminder")
    fired = set()  # (id, "YYYY-MM-DD HH:MM") -> khong lap trong cung phut
    logger.bind(tag=TAG).info(f"reminder scheduler bat dau [{getattr(conn,'device_id','?')}]")
    try:
        while True:
            await asyncio.sleep(interval)
            se = getattr(conn, "stop_event", None)
            if se is not None and se.is_set():
                break
            now = datetime.now()
            hhmm = now.strftime("%H:%M")
            minute_key = now.strftime("%Y-%m-%d %H:%M")
            for r in list_reminders(conn):
                if r["time"] != hhmm:
                    continue
                key = (r["id"], minute_key)
                if key in fired:
                    continue
                if _board_busy(conn):
                    # KHONG mark fired: board ranh lai trong cung phut nay se duoc thu lai
                    # (vong lap ~moi check_interval giay). Chi mark fired khi thuc su thu doc.
                    logger.bind(tag=TAG).info(f"reminder {r['time']}: board dang ban, bo qua lan nay")
                    continue
                fired.add(key)
                # Co llm_prompt -> LLM tu sinh cau (tuoi moi); khong thi doc message co dinh
                text = r.get("message")
                if r.get("llm_prompt"):
                    gen = await _llm_say(conn, r["llm_prompt"])
                    if gen:
                        text = gen
                if not text:
                    continue
                logger.bind(tag=TAG).info(f"NHAC {r['time']}: {text}")
                try:
                    await _speak(conn, text)
                except Exception as e:
                    logger.bind(tag=TAG).error(f"doc nhac loi: {e}")
            # don fired cua ngay truoc
            today = now.strftime("%Y-%m-%d")
            fired = {k for k in fired if k[1].startswith(today)}
    except asyncio.CancelledError:
        pass
    finally:
        logger.bind(tag=TAG).info(f"reminder scheduler dung [{getattr(conn,'device_id','?')}]")
