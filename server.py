import os
import ssl
import json
import time
import asyncio
import threading
from aiohttp import web
import qrcode
import io

class MobileServer:
    def __init__(self, host="0.0.0.0", port=8080, on_frame_callback=None, on_raw_frame_callback=None, on_audio_callback=None, on_client_status=None, on_telemetry_callback=None):
        self.host = host
        self.port = port
        self.on_frame_callback = on_frame_callback
        self.on_raw_frame_callback = on_raw_frame_callback
        self.on_audio_callback = on_audio_callback
        self.on_client_status = on_client_status
        self.on_telemetry_callback = on_telemetry_callback
        self.app = web.Application()
        self.runner = None
        self.site = None
        self.http_runner = None
        self.http_site = None
        self.http_port = 8088
        self.loop = None
        self.thread = None
        self.active_websockets = set()
        self.ws_slots = {} # ws -> "cam1" or "cam2"
        self.pcs = set() # Active WebRTC RTCPeerConnections
        self.is_running = False
        self.use_ssl = True
        
        # Bitrate metrics
        self.bytes_received_sec = 0
        self.bitrate_mbps = 0.0
        self.last_bitrate_calc = time.time()
        
        # Setup routes
        self.app.router.add_get('/', self.handle_index)
        self.app.router.add_get('/ws', self.handle_ws)
        self.app.router.add_post('/webrtc/offer', self.handle_webrtc_offer)
        self.app.router.add_get('/qr', self.handle_qr)
        self.app.router.add_get('/ping', self.handle_ping)

    async def handle_index(self, request):
        html_path = os.path.join(os.path.dirname(__file__), "mobile.html")
        if os.path.exists(html_path):
            with open(html_path, "r", encoding="utf-8") as f:
                content = f.read()
            return web.Response(text=content, content_type="text/html")
        return web.Response(text="<h1>OpenCam Studio Mobile Receiver Ready</h1>", content_type="text/html")

    async def handle_ping(self, request):
        return web.json_response({"status": "ok", "app": "OpenCamStudioPro"})

    async def handle_qr(self, request):
        client_url = self.get_url(local=False)
        qr = qrcode.QRCode(box_size=8, border=2)
        qr.add_data(client_url)
        qr.make(fit=True)
        img = qr.make_image(fill_color="#00f2fe", back_color="#181a20")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return web.Response(body=buf.getvalue(), content_type="image/png")

    def _assign_cam_slot(self, requested=None):
        if requested in ("cam1", "cam2"):
            return requested
        used = set(self.ws_slots.values())
        return "cam1" if "cam1" not in used else ("cam2" if "cam2" not in used else "cam1")

    async def handle_ws(self, request):
        ws = web.WebSocketResponse(max_msg_size=15*1024*1024, heartbeat=8.0, receive_timeout=25.0)
        await ws.prepare(request)
        
        req_cam = request.query.get("cam")
        cam_id = self._assign_cam_slot(f"cam{req_cam}" if req_cam in ("1", "2") else req_cam)
        self.active_websockets.add(ws)
        self.ws_slots[ws] = cam_id
        if self.on_client_status:
            self.on_client_status("connected", len(self.active_websockets), cam_id)

        try:
            async for msg in ws:
                if msg.type == web.WSMsgType.BINARY:
                    data = msg.data
                    if len(data) == 0:
                        continue
                    self.bytes_received_sec += len(data)
                        
                    # Packet router: 0x01: Video (JPEG), 0x02: Audio (PCM), 0xFF 0xD8: Raw JPEG fallback
                    if data[0] == 0x01:
                        if self.on_frame_callback:
                            self.on_frame_callback(data[1:], cam_id)
                    elif data[0] == 0x02:
                        if self.on_audio_callback:
                            self.on_audio_callback(data[1:])
                    elif len(data) > 2 and data[0] == 0xFF and data[1] == 0xD8:
                        if self.on_frame_callback:
                            self.on_frame_callback(data, cam_id)
                elif msg.type == web.WSMsgType.TEXT:
                    try:
                        payload = json.loads(msg.data)
                        if payload.get("type") == "telemetry" and self.on_telemetry_callback:
                            payload["cam_id"] = cam_id
                            self.on_telemetry_callback(payload)
                    except Exception:
                        pass
                elif msg.type == web.WSMsgType.ERROR:
                    break
        finally:
            self.active_websockets.discard(ws)
            closed_cam = self.ws_slots.pop(ws, "cam1")
            if self.on_client_status:
                self.on_client_status("disconnected", len(self.active_websockets), closed_cam)
        return ws

    async def handle_webrtc_offer(self, request):
        """Handles WebRTC SDP offer for hardware-accelerated low-latency H.264/VP8 streaming."""
        try:
            from aiortc import RTCPeerConnection, RTCSessionDescription
            import av
        except ImportError:
            return web.json_response({"error": "aiortc not installed"}, status=501)

        params = await request.json()
        offer = RTCSessionDescription(sdp=params["sdp"], type=params["type"])
        cam_id = params.get("cam_id", "cam1")

        pc = RTCPeerConnection()
        self.pcs.add(pc)

        @pc.on("connectionstatechange")
        async def on_connectionstatechange():
            if pc.connectionState in ("failed", "closed", "disconnected"):
                await pc.close()
                self.pcs.discard(pc)

        @pc.on("track")
        def on_track(track):
            if track.kind == "video":
                async def recv_video():
                    try:
                        while True:
                            frame = await track.recv()
                            bgr = frame.to_ndarray(format="bgr24")
                            self.bytes_received_sec += int(bgr.nbytes * 0.04) # approximate encoded bytes
                            if self.on_raw_frame_callback:
                                self.on_raw_frame_callback(bgr, cam_id)
                    except Exception:
                        pass
                asyncio.ensure_future(recv_video())
            elif track.kind == "audio":
                resampler = av.AudioResampler(format="s16", layout="mono", rate=44100)
                async def recv_audio():
                    try:
                        while True:
                            frame = await track.recv()
                            for resampled in resampler.resample(frame):
                                pcm = resampled.to_ndarray().tobytes()
                                if self.on_audio_callback:
                                    self.on_audio_callback(pcm)
                    except Exception:
                        pass
                asyncio.ensure_future(recv_audio())

        await pc.setRemoteDescription(offer)
        answer = await pc.createAnswer()
        await pc.setLocalDescription(answer)

        return web.json_response({
            "sdp": pc.localDescription.sdp,
            "type": pc.localDescription.type
        })

    def send_remote_command(self, cmd_dict):
        """Sends a JSON control command to connected phone(s)."""
        if not self.loop or not self.active_websockets:
            return
        msg = json.dumps(cmd_dict)
        for ws in list(self.active_websockets):
            if not ws.closed:
                asyncio.run_coroutine_threadsafe(ws.send_str(msg), self.loop)

    def get_bitrate_mbps(self):
        import time
        now = time.time()
        dt = now - self.last_bitrate_calc
        if dt >= 0.8:
            self.bitrate_mbps = (self.bytes_received_sec * 8.0) / (dt * 1000000.0)
            self.bytes_received_sec = 0
            self.last_bitrate_calc = now
        return self.bitrate_mbps

    def get_url(self, local=False):
        protocol = "https" if self.use_ssl else "http"
        if local:
            return f"{protocol}://127.0.0.1:{self.port}"
        from cert_gen import get_local_ip
        ip = get_local_ip()
        return f"{protocol}://{ip}:{self.port}"

    def start(self, use_ssl=True):
        if self.is_running:
            return
        self.use_ssl = use_ssl
        self.thread = threading.Thread(target=self._run_server, daemon=True)
        self.thread.start()

    def _run_server(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        
        ssl_ctx = None
        if self.use_ssl:
            from cert_gen import generate_self_signed_cert
            cert_path, key_path = generate_self_signed_cert()
            ssl_ctx = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
            ssl_ctx.load_cert_chain(cert_path, key_path)

        async def _init_app():
            self.runner = web.AppRunner(self.app)
            await self.runner.setup()
            self.site = web.TCPSite(self.runner, self.host, self.port, ssl_context=ssl_ctx)
            await self.site.start()

            # HTTP listener on port 8088 (Auto-redirects Wi-Fi users to HTTPS, and serves plain HTTP for USB localhost)
            try:
                http_app = web.Application()
                async def handle_http_entry(request):
                    host_hdr = request.headers.get("Host", "")
                    clean_host = host_hdr.split(":")[0] if host_hdr else "127.0.0.1"
                    if clean_host in ("localhost", "127.0.0.1"):
                        return await self.handle_index(request)
                    target_url = f"https://{clean_host}:{self.port}{request.path_qs}"
                    raise web.HTTPFound(target_url)

                http_app.router.add_get('/', handle_http_entry)
                http_app.router.add_get('/ws', self.handle_ws)
                http_app.router.add_post('/webrtc/offer', self.handle_webrtc_offer)
                http_app.router.add_get('/ping', self.handle_ping)
                self.http_runner = web.AppRunner(http_app)
                await self.http_runner.setup()
                self.http_site = web.TCPSite(self.http_runner, self.host, self.http_port)
                await self.http_site.start()
            except Exception as e:
                print(f"HTTP fallback server notice: {e}")

            self.is_running = True
            print(f"OpenCam Mobile Server started at {self.get_url()}")

        self.loop.run_until_complete(_init_app())
        self.loop.run_forever()

    def stop(self):
        if not self.is_running:
            return
        self.is_running = False
        if self.loop:
            async def _cleanup():
                for pc in list(self.pcs):
                    await pc.close()
                self.pcs.clear()
                if self.runner:
                    await self.runner.cleanup()
                if self.http_runner:
                    await self.http_runner.cleanup()
            asyncio.run_coroutine_threadsafe(_cleanup(), self.loop)
            self.loop.call_soon_threadsafe(self.loop.stop)
