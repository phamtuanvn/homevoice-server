import os
import wave
import uuid
import queue
import asyncio
import traceback
import threading
import opuslib_next
import json
import io
import time
import concurrent.futures
from abc import ABC, abstractmethod
from config.logger import setup_logging
from typing import Optional, Tuple, List, Dict, Any
from core.handle.receiveAudioHandle import startToChat
from core.handle.reportHandle import enqueue_asr_report
from core.utils.util import remove_punctuation_and_length
from core.handle.receiveAudioHandle import handleAudioMessage

TAG = __name__
logger = setup_logging()


class ASRProviderBase(ABC):
    def __init__(self):
        pass

    # Open audio channel
    async def open_audio_channels(self, conn):
        conn.asr_priority_thread = threading.Thread(
            target=self.asr_text_priority_thread, args=(conn,), daemon=True
        )
        conn.asr_priority_thread.start()

    # Process ASR audio in order
    def asr_text_priority_thread(self, conn):
        while not conn.stop_event.is_set():
            try:
                message = conn.asr_audio_queue.get(timeout=1)
                future = asyncio.run_coroutine_threadsafe(
                    handleAudioMessage(conn, message),
                    conn.loop,
                )
                future.result()
            except queue.Empty:
                continue
            except Exception as e:
                logger.bind(tag=TAG).error(
f"Failed to process ASR text: {str(e)}, type: {type(e).__name__}, stack: {traceback.format_exc()}"
                )
                continue

    # receive audio
    async def receive_audio(self, conn, audio, audio_have_voice):
        if conn.client_listen_mode == "auto" or conn.client_listen_mode == "realtime":
            have_voice = audio_have_voice
        else:
            have_voice = conn.client_have_voice
        
        conn.asr_audio.append(audio)
        if not have_voice and not conn.client_have_voice:
            conn.asr_audio = conn.asr_audio[-10:]
            return

        if conn.client_voice_stop:
            asr_audio_task = conn.asr_audio.copy()
            conn.asr_audio.clear()
            conn.reset_vad_states()

            if len(asr_audio_task) > 15:
                await self.handle_voice_stop(conn, asr_audio_task)

    # Handling voice stops
    async def handle_voice_stop(self, conn, asr_audio_task: List[bytes]):
        """Parallel processing of ASR and voiceprint recognition"""
        try:
            total_start_time = time.monotonic()
            
            # Prepare audio data
            if conn.audio_format == "pcm":
                pcm_data = asr_audio_task
            else:
                pcm_data = self.decode_opus(asr_audio_task)
            
            combined_pcm_data = b"".join(pcm_data)
            
            # Prepare WAV data in advance
            wav_data = None
            # Using a connected voiceprint recognition provider
            if conn.voiceprint_provider and combined_pcm_data:
                wav_data = self._pcm_to_wav(combined_pcm_data)
            
            
            # Define ASR tasks
            def run_asr():
                start_time = time.monotonic()
                try:
                    loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(loop)
                    try:
                        result = loop.run_until_complete(
                            self.speech_to_text(asr_audio_task, conn.session_id, conn.audio_format)
                        )
                        end_time = time.monotonic()
logger.bind(tag=TAG).info(f"ASR time-consuming: {end_time - start_time:.3f}s")
                        return result
                    finally:
                        loop.close()
                except Exception as e:
                    end_time = time.monotonic()
logger.bind(tag=TAG).error(f"ASR failed: {e}")
                    return ("", None)
            
            # Define the voiceprint recognition task
            def run_voiceprint():
                if not wav_data:
                    return None
                try:
                    loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(loop)
                    try:
                        # Using a connected voiceprint recognition provider
                        result = loop.run_until_complete(
                            conn.voiceprint_provider.identify_speaker(wav_data, conn.session_id)
                        )
                        return result
                    finally:
                        loop.close()
                except Exception as e:
logger.bind(tag=TAG).error(f"Voiceprint recognition failed: {e}")
                    return None
            
            # Run in parallel using thread pool executors
            parallel_start_time = time.monotonic()
            
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as thread_executor:
                asr_future = thread_executor.submit(run_asr)
                
                if conn.voiceprint_provider and wav_data:
                    voiceprint_future = thread_executor.submit(run_voiceprint)
                    
                    # Wait for both threads to complete
                    asr_result = asr_future.result(timeout=15)
                    voiceprint_result = voiceprint_future.result(timeout=15)
                    
                    results = {"asr": asr_result, "voiceprint": voiceprint_result}
                else:
                    asr_result = asr_future.result(timeout=15)
                    results = {"asr": asr_result, "voiceprint": None}
            
            
            # Processing results
            raw_text, file_path = results.get("asr", ("", None))
            speaker_name = results.get("voiceprint", None)
            
            # Record recognition results
            if raw_text:
logger.bind(tag=TAG).info(f"Recognize text: {raw_text}")
            if speaker_name:
logger.bind(tag=TAG).info(f"Identify speaker: {speaker_name}")
            
            # Performance monitoring
            total_time = time.monotonic() - total_start_time
logger.bind(tag=TAG).info(f"Total processing time: {total_time:.3f}s")
            
            # Check text length
            text_len, _ = remove_punctuation_and_length(raw_text)
            self.stop_ws_connection()

            # Loc cau qua ngan truoc khi goi LLM: nhieu mic / wake-word misfire thuong bi ASR
            # phien thanh 1 ky tu vo nghia ("あ", "そ"...) -> moi lan lai goi Claude = dot tien.
            # Tu Nhat co nghia toi thieu 2 ky tu (はい/うん/なに). Cho phep chinh qua config.
            min_len = 2
            try:
                min_len = int(getattr(conn, "config", {}).get("asr_min_text_length", 2))
            except Exception:
                min_len = 2

            if 0 < text_len < min_len:
                logger.bind(tag=TAG).info(
                    f"Bo qua ASR qua ngan ({text_len} ky tu), khong goi LLM: {raw_text}"
                )
            elif text_len >= min_len:
                # Construct a JSON string containing speaker information
                enhanced_text = self._build_enhanced_text(raw_text, speaker_name)

                # Report using custom modules
                await startToChat(conn, enhanced_text)
                enqueue_asr_report(conn, enhanced_text, asr_audio_task)
                
        except Exception as e:
logger.bind(tag=TAG).error(f"Failed to process voice stop: {e}")
            import traceback
logger.bind(tag=TAG).debug(f"Exception details: {traceback.format_exc()}")

    def _build_enhanced_text(self, text: str, speaker_name: Optional[str]) -> str:
        """Construct text containing speaker information"""
        if speaker_name and speaker_name.strip():
            return json.dumps({
                "speaker": speaker_name,
                "content": text
            }, ensure_ascii=False)
        else:
            return text

    def _pcm_to_wav(self, pcm_data: bytes) -> bytes:
        """Convert PCM data to WAV format"""
        if len(pcm_data) == 0:
logger.bind(tag=TAG).warning("PCM data is empty, WAV cannot be converted")
            return b""
        
        # Make sure the data length is even (16 bit audio)
        if len(pcm_data) % 2 != 0:
            pcm_data = pcm_data[:-1]
        
        # Create WAV file header
        wav_buffer = io.BytesIO()
        try:
            with wave.open(wav_buffer, 'wb') as wav_file:
wav_file.setnchannels(1) # Mono
wav_file.setsampwidth(2) # 16 bits
wav_file.setframerate(16000) # 16kHz sampling rate
                wav_file.writeframes(pcm_data)
            
            wav_buffer.seek(0)
            wav_data = wav_buffer.read()
            
            return wav_data
        except Exception as e:
logger.bind(tag=TAG).error(f"WAV conversion failed: {e}")
            return b""

    def stop_ws_connection(self):
        pass

    def save_audio_to_file(self, pcm_data: List[bytes], session_id: str) -> str:
        """PCM data saved as WAV file"""
        module_name = __name__.split(".")[-1]
        file_name = f"asr_{module_name}_{session_id}_{uuid.uuid4()}.wav"
        file_path = os.path.join(self.output_dir, file_name)

        with wave.open(file_path, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)  # 2 bytes = 16-bit
            wf.setframerate(16000)
            wf.writeframes(b"".join(pcm_data))

        return file_path

    @abstractmethod
    async def speech_to_text(
        self, opus_data: List[bytes], session_id: str, audio_format="opus"
    ) -> Tuple[Optional[str], Optional[str]]:
        """Convert speech data to text"""
        pass

    @staticmethod
    def decode_opus(opus_data: List[bytes]) -> List[bytes]:
        """Decode Opus audio data to PCM data"""
        try:
            decoder = opuslib_next.Decoder(16000, 1)
            pcm_data = []
buffer_size = 960 # Process 960 sample points each time (60ms at 16kHz)
            
            for i, opus_packet in enumerate(opus_data):
                try:
                    if not opus_packet or len(opus_packet) == 0:
                        continue
                    
                    pcm_frame = decoder.decode(opus_packet, buffer_size)
                    if pcm_frame and len(pcm_frame) > 0:
                        pcm_data.append(pcm_frame)
                        
                except opuslib_next.OpusError as e:
logger.bind(tag=TAG).warning(f"Opus decoding error, skipping packet {i}: {e}")
                except Exception as e:
logger.bind(tag=TAG).error(f"Audio processing error, packet {i}: {e}")
            
            return pcm_data
            
        except Exception as e:
logger.bind(tag=TAG).error(f"An error occurred during the audio decoding process: {e}")
            return []
