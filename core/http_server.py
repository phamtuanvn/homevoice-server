import asyncio
import os
from aiohttp import web
from config.logger import setup_logging
from core.api.ota_handler import OTAHandler
from core.api.vision_handler import VisionHandler

TAG = __name__


class SimpleHttpServer:
    def __init__(self, config: dict):
        self.config = config
        self.logger = setup_logging()
        self.ota_handler = OTAHandler(config)
        self.vision_handler = VisionHandler(config)

    def _serve_file(self, request, section: str, ten: str):
        cfg = self.config["server"].get(section) or {}
        path = cfg.get("path", "")
        if not path or not os.path.isfile(path):
            self.logger.bind(tag=TAG).error(f"Không tìm thấy file {ten}: {path!r}")
            return web.Response(status=404, text=f"{ten} not found")
        self.logger.bind(tag=TAG).info(
            f"Thiết bị {request.headers.get('device-id', '?')} đang tải {ten} ({os.path.getsize(path)} byte)"
        )
        return web.FileResponse(path, headers={"Content-Type": "application/octet-stream"})

    async def handle_firmware(self, request):
        """Phát firmware (phân vùng app) cho thiết bị tự nạp qua OTA — server.firmware.path"""
        return self._serve_file(request, "firmware", "firmware")

    async def handle_model(self, request):
        """Phát srmodels.bin (phân vùng model = wake word) — server.model.path

        OTA chuẩn KHÔNG ghi được phân vùng này, nên firmware tự tải file này rồi ghi thẳng vào đó.
        """
        return self._serve_file(request, "model", "srmodels")

    def _get_websocket_url(self, local_ip: str, port: int) -> str:
        """Get the websocket address

        Args:
            local_ip: local IP address
            port: port number

        Returns:
            str: websocket address
        """
        server_config = self.config["server"]
        websocket_config = server_config.get("websocket")

        if websocket_config and "你" not in websocket_config:
            return websocket_config
        else:
            return f"ws://{local_ip}:{port}/xiaozhi/v1/"

    async def start(self):
        server_config = self.config["server"]
        host = server_config.get("ip", "0.0.0.0")
        port = int(server_config.get("http_port", 8003))

        if port:
            app = web.Application()

            read_config_from_api = server_config.get("read_config_from_api", False)

            if not read_config_from_api:
                # If the admin console isn't enabled and this is a standalone module run,
                # add a simple OTA endpoint too, to hand out the websocket endpoint
                app.add_routes(
                    [
                        web.get("/xiaozhi/ota/", self.ota_handler.handle_get),
                        web.post("/xiaozhi/ota/", self.ota_handler.handle_post),
                        web.options("/xiaozhi/ota/", self.ota_handler.handle_post),
                    ]
                )
            # Add routes
            app.add_routes(
                [
                    web.get("/xiaozhi/firmware.bin", self.handle_firmware),
                    web.get("/xiaozhi/srmodels.bin", self.handle_model),
                    web.get("/mcp/vision/explain", self.vision_handler.handle_get),
                    web.post("/mcp/vision/explain", self.vision_handler.handle_post),
                    web.options("/mcp/vision/explain", self.vision_handler.handle_post),
                ]
            )

            # Run the service
            runner = web.AppRunner(app)
            await runner.setup()
            site = web.TCPSite(runner, host, port)
            await site.start()

            # Keep the service running
            while True:
                await asyncio.sleep(3600)  # check once every hour
