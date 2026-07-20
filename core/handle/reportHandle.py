"""
TTSThe reporting function has been integrated intoConnectionHandlerin class。

Reporting functions include：
1. Each connection object has its own reporting queue and processing thread
2. The life cycle of the reporting thread is bound to the connection object
3. useConnectionHandler.enqueue_tts_reportmethod to report

Please refer to the specific implementationcore/connection.pyRelevant code in。
"""

import time

import opuslib_next

from config.manage_api_client import report as manage_report

TAG = __name__


def report(conn, type, text, opus_data, report_time):
    """Execute chat record reporting operation

    Args:
        conn: connection object
        type: Report type，1for users，2for the intelligent agent
        text: synthetic text
        opus_data: opusaudio data
        report_time: Reporting time
    """
    # [TU CHU / PRIVACY] Vo hieu hoa upload hoi thoai len manager-api. Day la diem nghen
    # duy nhat moi duong upload (enqueue_asr_report/enqueue_tts_report -> _process_report -> report)
    # deu di qua. Chan o day => du config co bat manager-api cung KHONG bao gio gui text/audio ra ngoai.
    # Tang 3b se go han subsystem manager-api trong connection.py/textHandle.py (can chay server de test).
    return
    try:
        if opus_data:
            audio_data = opus_to_wav(conn, opus_data)
        else:
            audio_data = None
        # Execute reporting
        manage_report(
            mac_address=conn.device_id,
            session_id=conn.session_id,
            chat_type=type,
            content=text,
            audio=audio_data,
            report_time=report_time,
        )
    except Exception as e:
        conn.logger.bind(tag=TAG).error(f"Failed to report chat history: {e}")


def opus_to_wav(conn, opus_data):
    """WillOpusdata converted toWAVformat byte stream

    Args:
        output_dir: Output directory（Preserve parameters to keep interfaces compatible）
        opus_data: opusaudio data

    Returns:
        bytes: WAVformat audio data
    """
    decoder = opuslib_next.Decoder(16000, 1)  # 16kHz, mono
    pcm_data = []

    for opus_packet in opus_data:
        try:
            pcm_frame = decoder.decode(opus_packet, 960)  # 960 samples = 60ms
            pcm_data.append(pcm_frame)
        except opuslib_next.OpusError as e:
            conn.logger.bind(tag=TAG).error(f"Opusdecoding error: {e}", exc_info=True)

    if not pcm_data:
        raise ValueError("no validPCMdata")

    # createWAVFile header
    pcm_data_bytes = b"".join(pcm_data)
    num_samples = len(pcm_data_bytes) // 2  # 16-bit samples

    # WAVFile header
    wav_header = bytearray()
    wav_header.extend(b"RIFF")  # ChunkID
    wav_header.extend((36 + len(pcm_data_bytes)).to_bytes(4, "little"))  # ChunkSize
    wav_header.extend(b"WAVE")  # Format
    wav_header.extend(b"fmt ")  # Subchunk1ID
    wav_header.extend((16).to_bytes(4, "little"))  # Subchunk1Size
    wav_header.extend((1).to_bytes(2, "little"))  # AudioFormat (PCM)
    wav_header.extend((1).to_bytes(2, "little"))  # NumChannels
    wav_header.extend((16000).to_bytes(4, "little"))  # SampleRate
    wav_header.extend((32000).to_bytes(4, "little"))  # ByteRate
    wav_header.extend((2).to_bytes(2, "little"))  # BlockAlign
    wav_header.extend((16).to_bytes(2, "little"))  # BitsPerSample
    wav_header.extend(b"data")  # Subchunk2ID
    wav_header.extend(len(pcm_data_bytes).to_bytes(4, "little"))  # Subchunk2Size

    # return completeWAVdata
    return bytes(wav_header) + pcm_data_bytes


def enqueue_tts_report(conn, text, opus_data):
    if not conn.read_config_from_api or conn.need_bind or not conn.report_tts_enable:
        return
    if conn.chat_history_conf == 0:
        return
    """WillTTSData is added to the reporting queue

    Args:
        conn: connection object
        text: synthetic text
        opus_data: opusaudio data
    """
    try:
        # Queue using connection objects，Pass in text and binary data instead of file paths
        if conn.chat_history_conf == 2:
            conn.report_queue.put((2, text, opus_data, int(time.time())))
            conn.logger.bind(tag=TAG).debug(
                f"TTSThe data has been added to the reporting queue: {conn.device_id}, audio size: {len(opus_data)} "
            )
        else:
            conn.report_queue.put((2, text, None, int(time.time())))
            conn.logger.bind(tag=TAG).debug(
                f"TTSThe data has been added to the reporting queue: {conn.device_id}, Do not report audio"
            )
    except Exception as e:
        conn.logger.bind(tag=TAG).error(f"join inTTSFailed to report queue: {text}, {e}")


def enqueue_asr_report(conn, text, opus_data):
    if not conn.read_config_from_api or conn.need_bind or not conn.report_asr_enable:
        return
    if conn.chat_history_conf == 0:
        return
    """WillASRData is added to the reporting queue

    Args:
        conn: connection object
        text: synthetic text
        opus_data: opusaudio data
    """
    try:
        # Queue using connection objects，Pass in text and binary data instead of file paths
        if conn.chat_history_conf == 2:
            conn.report_queue.put((1, text, opus_data, int(time.time())))
            conn.logger.bind(tag=TAG).debug(
                f"ASRThe data has been added to the reporting queue: {conn.device_id}, audio size: {len(opus_data)} "
            )
        else:
            conn.report_queue.put((1, text, None, int(time.time())))
            conn.logger.bind(tag=TAG).debug(
                f"ASRThe data has been added to the reporting queue: {conn.device_id}, Do not report audio"
            )
    except Exception as e:
        conn.logger.bind(tag=TAG).debug(f"join inASRFailed to report queue: {text}, {e}")
