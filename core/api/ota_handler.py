import json
import time
from aiohttp import web
from core.utils.util import get_local_ip
from core.api.base_handler import BaseHandler

TAG = __name__


class OTAHandler(BaseHandler):
    def __init__(self, config: dict):
        super().__init__(config)

    def _get_websocket_url(self, local_ip: str, port: int) -> str:
        """Getwebsocketaddress

        Args:
            local_ip: localIPaddress
            port: port number

        Returns:
            str: websocketaddress
        """
        server_config = self.config["server"]
        websocket_config = server_config.get("websocket", "")

        if "your" not in websocket_config:
            return websocket_config
        else:
            return f"ws://{local_ip}:{port}/xiaozhi/v1/"

    async def handle_post(self, request):
        """deal with OTA POST ask"""
        try:
            data = await request.text()
            self.logger.bind(tag=TAG).debug(f"OTARequest method: {request.method}")
            self.logger.bind(tag=TAG).debug(f"OTARequest header: {request.headers}")
            self.logger.bind(tag=TAG).debug(f"OTARequest data: {data}")

            device_id = request.headers.get("device-id", "")
            if device_id:
                self.logger.bind(tag=TAG).info(f"OTARequest deviceID: {device_id}")
            else:
                raise Exception("OTARequest deviceIDis empty")

            data_json = json.loads(data)

            server_config = self.config["server"]
            port = int(server_config.get("port", 8000))
            local_ip = get_local_ip()

            # Phát firmware qua OTA nếu server.firmware được cấu hình.
            # Không cấu hình -> giữ hành vi cũ: trả lại đúng version của thiết bị, url rỗng (không nâng cấp).
            device_version = data_json["application"].get("version", "1.0.0")
            firmware_config = server_config.get("firmware") or {}
            firmware_version = firmware_config.get("version") or device_version
            firmware_url = firmware_config.get("url", "")
            if firmware_url:
                self.logger.bind(tag=TAG).info(
                    f"OTA: thiết bị {device_id} đang ở {device_version}, "
                    f"server phát {firmware_version} tại {firmware_url}"
                )

            return_json = {
                "server_time": {
                    "timestamp": int(round(time.time() * 1000)),
                    "timezone_offset": server_config.get("timezone_offset", 8) * 60,
                },
                "firmware": {
                    "version": firmware_version,
                    "url": firmware_url,
                },
                "websocket": {
                    "url": self._get_websocket_url(local_ip, port),
                },
            }

            # Phan vung "model" (srmodels.bin = wake word) nam ngoai OTA chuan.
            # Firmware >= 1.7.8 doc khoi nay, so version voi cai da ghi trong NVS, khac thi tu ghi.
            model_config = server_config.get("model") or {}
            if model_config.get("url"):
                return_json["model"] = {
                    "version": model_config.get("version", ""),
                    "url": model_config["url"],
                }
                self.logger.bind(tag=TAG).info(
                    f"OTA: phát wake word model {model_config.get('version')} tại {model_config['url']}"
                )
            response = web.Response(
                text=json.dumps(return_json, separators=(",", ":")),
                content_type="application/json",
            )
        except Exception as e:
            return_json = {"success": False, "message": "request error."}
            response = web.Response(
                text=json.dumps(return_json, separators=(",", ":")),
                content_type="application/json",
            )
        finally:
            self._add_cors_headers(response)
            return response

    async def handle_get(self, request):
        """deal with OTA GET ask"""
        try:
            server_config = self.config["server"]
            local_ip = get_local_ip()
            port = int(server_config.get("port", 8000))
            websocket_url = self._get_websocket_url(local_ip, port)
            message = f"OTAThe interface is running normally，Sent to devicewebsocketThe address is：{websocket_url}"
            response = web.Response(text=message, content_type="text/plain")
        except Exception as e:
            self.logger.bind(tag=TAG).error(f"OTA GETRequest exception: {e}")
            response = web.Response(text="OTAInterface exception", content_type="text/plain")
        finally:
            self._add_cors_headers(response)
            return response
