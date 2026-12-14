#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
=============================================================================
REVS NOVEL STUDIO — DEDICATED MOBILE LAN SERVER
- Serves the mobile PWA web client on local Wi-Fi / LAN
- Direct zero-latency bridge to AppApi (Library, Chapters, Gemini AI Translations)
- Generates ASCII QR code in the terminal for one-tap phone camera scanning
=============================================================================
"""

import os
import sys
import json
import socket
import mimetypes
import urllib.parse
import http.server
import socketserver
import shutil

# Ensure parent directory is in sys.path to access main AppApi
PARENT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PARENT_DIR not in sys.path:
    sys.path.insert(0, PARENT_DIR)

try:
    from main import AppApi
except Exception as e:
    print(f"[!] Warning: AppApi import fallback: {e}")
    AppApi = None

MOBILE_DIR = os.path.dirname(os.path.abspath(__file__))
PORT = 8088

# Try importing qrcode for terminal QR display
try:
    import qrcode
    HAS_QRCODE = True
except ImportError:
    HAS_QRCODE = False


def get_local_ip():
    """Finds the best reachable local network IPv4 address."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # Does not actually establish connection, but selects primary outbound interface
        s.connect(('8.8.8.8', 80))
        ip = s.getsockname()[0]
    except Exception:
        ip = '127.0.0.1'
    finally:
        s.close()
    return ip


class MobileNovelRequestHandler(http.server.BaseHTTPRequestHandler):
    api_instance = None

    def log_message(self, format, *args):
        # Keep terminal clean; log only errors or api calls if needed
        pass

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.end_headers()

    def do_GET(self):
        self._handle_request(send_body=True)

    def do_HEAD(self):
        self._handle_request(send_body=False)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path.startswith("/api/"):
            method_name = parsed.path[len("/api/"):].strip("/")
            content_len = int(self.headers.get("Content-Length", 0) or 0)
            raw_body = self.rfile.read(content_len) if content_len > 0 else b"{}"
            try:
                body_json = json.loads(raw_body.decode("utf-8")) if raw_body else {}
            except Exception:
                body_json = {}

            args = body_json.get("args", []) if isinstance(body_json, dict) else []
            kwargs = body_json.get("kwargs", {}) if isinstance(body_json, dict) else {}

            if not self.api_instance or not hasattr(self.api_instance, method_name):
                self._send_json({"error": f"API method '{method_name}' not found"}, status=404)
                return

            try:
                fn = getattr(self.api_instance, method_name)
                result = fn(*args, **kwargs)
                self._send_json(result, status=200)
            except Exception as ex:
                self._send_json({"error": str(ex)}, status=500)
            return

        self.send_error(404, "Not Found")

    def _handle_request(self, send_body=True):
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)

        # Health endpoint
        if parsed.path == "/health":
            self._send_json({"status": "ok", "service": "Revs Novel Mobile Server"})
            return

        # Cover image endpoint
        if parsed.path == "/cover":
            fpath = qs.get("path", [""])[0]
            if not fpath or not os.path.isfile(fpath):
                self.send_error(404, "Cover not found")
                return
            ext = os.path.splitext(fpath)[1].lower()
            if ext not in (".jpg", ".jpeg", ".png", ".webp", ".gif", ".svg", ".ico"):
                self.send_error(403, "Invalid image format")
                return
            mime = mimetypes.guess_type(fpath)[0] or "image/jpeg"
            sz = os.path.getsize(fpath)
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(sz))
            self.send_header("Cache-Control", "public, max-age=86400")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            if send_body:
                with open(fpath, "rb") as f:
                    shutil.copyfileobj(f, self.wfile)
            return

        # Static Mobile Files
        req_path = parsed.path.lstrip("/")
        if not req_path:
            req_path = "index.html"

        target_file = os.path.abspath(os.path.join(MOBILE_DIR, req_path))
        # Ensure path does not escape MOBILE_DIR
        if not target_file.startswith(MOBILE_DIR):
            self.send_error(403, "Forbidden")
            return

        if not os.path.isfile(target_file):
            # Fallback to index.html for SPA routing
            target_file = os.path.join(MOBILE_DIR, "index.html")

        ext = os.path.splitext(target_file)[1].lower()
        mime_map = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
            ".json": "application/json; charset=utf-8",
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".svg": "image/svg+xml",
            ".ico": "image/x-icon",
        }
        mime = mime_map.get(ext) or mimetypes.guess_type(target_file)[0] or "application/octet-stream"
        sz = os.path.getsize(target_file)

        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(sz))
        self.send_header("Access-Control-Allow-Origin", "*")
        if ext in (".html", ".json"):
            self.send_header("Cache-Control", "no-cache")
        else:
            self.send_header("Cache-Control", "public, max-age=3600")
        self.end_headers()

        if send_body:
            with open(target_file, "rb") as f:
                shutil.copyfileobj(f, self.wfile)

    def _send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)


class ThreadedMobileServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def start_server(port=PORT):
    local_ip = get_local_ip()
    url = f"http://{local_ip}:{port}"
    localhost_url = f"http://127.0.0.1:{port}"

    # Initialize AppApi
    api = AppApi() if AppApi else None
    MobileNovelRequestHandler.api_instance = api

    # Start Server on 0.0.0.0 (all interfaces)
    server_address = ("0.0.0.0", port)
    try:
        httpd = ThreadedMobileServer(server_address, MobileNovelRequestHandler)
    except OSError:
        port = port + 1
        url = f"http://{local_ip}:{port}"
        localhost_url = f"http://127.0.0.1:{port}"
        server_address = ("0.0.0.0", port)
        httpd = ThreadedMobileServer(server_address, MobileNovelRequestHandler)

    print("\n" + "=" * 54)
    print("      📱 REVS NOVEL STUDIO — MOBİL SUNUCU 📱")
    print("=" * 54)
    print(f" [✓] Yerel Ağ (Wi-Fi) URL : {url}")
    print(f" [✓] Bilgisayar Yerel URL : {localhost_url}")
    print("-" * 54)
    print(" 📸 Telefonunuzun kamerasıyla QR kodu tarayarak")
    print("    doğrudan mobil okuyucuya bağlanabilirsiniz:")
    print("-" * 54)

    if HAS_QRCODE:
        try:
            qr = qrcode.QRCode(box_size=1, border=2)
            qr.add_data(url)
            qr.print_ascii(invert=True)
        except Exception as qre:
            print(f"    (QR Code oluşturulamadı: {qre})")
    else:
        print("    (pip install qrcode ile terminal QR desteği açılabilir)")

    print("-" * 54)
    print(" [i] Sunucu arka planda çalışıyor. Durdurmak için Ctrl+C.")
    print("=" * 54 + "\n")

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[!] Mobil sunucu durduruldu.")
        httpd.server_close()


if __name__ == "__main__":
    p = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else PORT
    start_server(p)
