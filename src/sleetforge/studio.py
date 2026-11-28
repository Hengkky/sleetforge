"""Loopback-only theme fitting room, using the existing compiler engine."""

from __future__ import annotations

import hmac
import json
import re
import secrets
import shutil
import struct
import subprocess
import tempfile
import threading
import time
import webbrowser
import zipfile
import zlib
from dataclasses import dataclass
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .color import RGB
from .extract import cluster_pixels, derive_palette, read_pixels
from .render import render_theme
from .validate import validate_bundle


STATIC = Path(__file__).with_name("web")
MAX_UPLOAD = 12 * 1024 * 1024
MAX_JOBS = 6
JOB_TTL = 60 * 60
PRESETS = (
    ("source", "Follow Wallpaper", "source", None),
    ("icy", "Icy Glass", "cool", "#70C8CF"),
    ("ember", "Warm Ember", "warm", "#D9A071"),
)


class StudioError(ValueError):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def image_suffix(data: bytes) -> str:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return ".webp"
    raise StudioError("Pilih gambar PNG, JPEG, atau WebP. SVG dan video belum didukung Studio.")


@lru_cache(maxsize=1)
def sample_image() -> bytes:
    """Original, generated mountain landscape; no downloaded artwork."""
    width, height = 640, 360
    rows = bytearray()
    for y in range(height):
        rows.append(0)
        for x in range(width):
            sky = RGB(141, 186, 193).blend(RGB(232, 231, 208), x / width * 0.6)
            sky = sky.blend(RGB(28, 66, 75), y / height * 0.4)
            distant = 100 + abs(x - 420) * 0.38
            middle = 160 + abs(x - 200) * 0.32
            foreground = 230 + abs(x - 530) * 0.15
            color = sky
            if y >= distant:
                color = RGB(76, 121, 132) if y > distant + 22 else RGB(203, 222, 220)
            if y >= middle:
                color = RGB(39, 86, 96) if y > middle + 18 else RGB(135, 180, 184)
            if y >= foreground:
                color = RGB(12, 45, 56)
            if (x * 17 + y * 31) % 197 == 0:
                color = color.blend(RGB(235, 247, 247), 0.35)
            rows.extend((color.r, color.g, color.b))

    def chunk(kind: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(kind + payload) & 0xFFFFFFFF
        return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", crc)

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


@dataclass
class Job:
    created: float
    directory: Path
    payload: dict


class StudioState:
    def __init__(self):
        self.secret = secrets.token_urlsafe(32)
        self.temporary = tempfile.TemporaryDirectory(prefix="sleetforge-studio-")
        self.root = Path(self.temporary.name)
        self.jobs: dict[str, Job] = {}
        self.lock = threading.RLock()
        self.workers = threading.BoundedSemaphore(2)
        self.sample = sample_image()

    def close(self) -> None:
        self.temporary.cleanup()

    def _expire(self) -> None:
        now = time.monotonic()
        for job_id, job in list(self.jobs.items()):
            if now - job.created > JOB_TTL:
                shutil.rmtree(job.directory)
                del self.jobs[job_id]

    def build(self, data: bytes, name: str, seed: str | None) -> dict:
        if not name.strip() or len(name) > 48 or any(not char.isprintable() for char in name):
            raise StudioError("Nama tema harus 1-48 karakter, tanpa baris baru.")
        seed_color = RGB.from_hex(seed) if seed else None
        suffix = image_suffix(data)
        if not self.workers.acquire(blocking=False):
            raise StudioError("Studio sedang memproses gambar lain. Coba lagi sebentar.", 429)
        job_id = secrets.token_hex(16)
        directory = self.root / job_id
        try:
            directory.mkdir()
            source = directory / ("upload" + suffix)
            source.write_bytes(data)
            clusters = cluster_pixels(read_pixels(source))
            preview = directory / "wallpaper.jpg"
            # Never serve an uploaded file directly, including its metadata.
            result = subprocess.run(
                ["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(source),
                 "-vf", "scale=1280:720:force_original_aspect_ratio=decrease",
                 "-frames:v", "1", "-map_metadata", "-1", str(preview)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30,
            )
            if result.returncode:
                raise StudioError("Gambar tidak bisa dibuatkan preview. Coba gambar lain.")
            source.unlink()
            variants = []
            for preset_id, label, temperature, default_seed in PRESETS:
                effective_seed = seed_color or (RGB.from_hex(default_seed) if default_seed else None)
                palette = derive_palette(name.strip(), clusters, temperature, effective_seed)
                output = directory / preset_id
                seed_hex = effective_seed.hex if effective_seed else None
                render_theme(palette, output, "wallpaper" + suffix, temperature=temperature, seed=seed_hex)
                errors = validate_bundle(output)
                if errors:
                    raise RuntimeError("Generated bundle did not pass validation")
                manifest = json.loads((output / "manifest.json").read_text())
                archive = directory / f"{preset_id}.zip"
                with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as handle:
                    for relative in [*manifest["files"], "manifest.json"]:
                        handle.write(output / relative, f"{manifest['slug']}/{relative}")
                variants.append({
                    "id": preset_id, "label": label, "palette": palette.to_dict(),
                    "seed": seed_hex,
                    "contrast": round(palette.color("foreground").contrast(palette.color("background")), 2),
                    "files": [*manifest["files"], "manifest.json"],
                    "export": f"/api/jobs/{job_id}/{preset_id}.zip",
                    "preview": f"/api/jobs/{job_id}/{preset_id}.svg",
                })
            payload = {"id": job_id, "image": f"/api/jobs/{job_id}/wallpaper.jpg", "variants": variants}
            with self.lock:
                self._expire()
                while len(self.jobs) >= MAX_JOBS:
                    oldest = next(iter(self.jobs))
                    shutil.rmtree(self.jobs.pop(oldest).directory)
                self.jobs[job_id] = Job(time.monotonic(), directory, payload)
            return payload
        except Exception:
            shutil.rmtree(directory, ignore_errors=True)
            raise
        finally:
            self.workers.release()

    def artifact(self, job_id: str, artifact: str) -> tuple[bytes, str, str | None]:
        with self.lock:
            self._expire()
            job = self.jobs.get(job_id)
            if job is None:
                raise StudioError("Sesi preview kedaluwarsa. Generate ulang untuk export.", 404)
            if artifact == "wallpaper.jpg":
                return (job.directory / artifact).read_bytes(), "image/jpeg", None
            for preset_id, _, _, _ in PRESETS:
                if artifact == f"{preset_id}.svg":
                    return (job.directory / preset_id / "preview.svg").read_bytes(), "image/svg+xml", None
                if artifact == f"{preset_id}.zip":
                    slug = json.loads((job.directory / preset_id / "manifest.json").read_text())["slug"]
                    return (job.directory / artifact).read_bytes(), "application/zip", f"{slug}-{preset_id}.zip"
        raise StudioError("File tidak ditemukan.", 404)


class StudioServer(ThreadingHTTPServer):
    daemon_threads = False
    block_on_close = True

    def __init__(self, port: int = 8765):
        self.state = None
        super().__init__(("127.0.0.1", port), StudioHandler)
        try:
            self.state = StudioState()
        except Exception:
            super().server_close()
            raise
        self.origin = f"http://127.0.0.1:{self.server_port}"

    def service_actions(self) -> None:
        with self.state.lock:
            self.state._expire()

    def server_close(self) -> None:
        # Let active requests finish before removing their temporary files.
        super().server_close()
        if self.state is not None:
            self.state.close()


class StudioHandler(BaseHTTPRequestHandler):
    server: StudioServer
    server_version = "SleetforgeStudio/0.1"

    def setup(self) -> None:
        super().setup()
        self.connection.settimeout(20)

    def log_message(self, format: str, *args) -> None:
        # Do not persist filenames, user input, or browser session tokens.
        pass

    def _guard(self, *, mutation: bool = False) -> None:
        expected_host = f"127.0.0.1:{self.server.server_port}"
        if self.headers.get("Host") != expected_host:
            raise StudioError("Host tidak diizinkan. Gunakan alamat 127.0.0.1 Studio.", 403)
        if self.headers.get("Sec-Fetch-Site") == "cross-site":
            raise StudioError("Permintaan lintas situs ditolak.", 403)
        if mutation:
            if self.headers.get("Origin") != self.server.origin:
                raise StudioError("Origin tidak diizinkan.", 403)
            supplied = self.headers.get("X-Studio-Token", "")
            if not hmac.compare_digest(supplied.encode(), self.server.state.secret.encode()):
                raise StudioError("Sesi browser tidak valid. Muat ulang Studio.", 403)

    def _send(self, data: bytes, content_type: str, status: int = 200, filename: str | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "img-src 'self' blob: data:; connect-src 'self'; font-src 'self'; "
                         "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(data)

    def _json(self, payload: dict, status: int = 200) -> None:
        self._send(json.dumps(payload).encode(), "application/json; charset=utf-8", status)

    def _failure(self, error: Exception) -> None:
        self.close_connection = True
        if isinstance(error, StudioError):
            self._json({"error": str(error)}, error.status)
        elif isinstance(error, (ValueError, RuntimeError, subprocess.TimeoutExpired)):
            self._json({"error": "Gambar atau warna tidak dapat diproses. Coba PNG/JPEG/WebP lain dan seed #RRGGBB."}, 400)
        else:
            self._json({"error": "Studio gagal memproses permintaan. Periksa FFmpeg dan ruang disk."}, 500)

    def do_GET(self) -> None:
        try:
            self._guard()
            path = urlsplit(self.path).path
            if path == "/":
                html = (STATIC / "index.html").read_text().replace("__STUDIO_TOKEN__", self.server.state.secret)
                self._send(html.encode(), "text/html; charset=utf-8")
            elif path in ("/app.js", "/style.css"):
                kind = "text/javascript" if path.endswith(".js") else "text/css"
                self._send((STATIC / path[1:]).read_bytes(), kind + "; charset=utf-8")
            elif path == "/favicon.svg":
                self._send((STATIC / "favicon.svg").read_bytes(), "image/svg+xml")
            elif path == "/sample.png":
                self._send(self.server.state.sample, "image/png")
            elif match := re.fullmatch(r"/api/jobs/([a-f0-9]{32})/(wallpaper\.jpg|(?:source|icy|ember)\.(?:zip|svg))", path):
                data, kind, filename = self.server.state.artifact(*match.groups())
                self._send(data, kind, filename=filename)
            else:
                raise StudioError("Halaman tidak ditemukan.", 404)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as error:
            self._failure(error)

    def do_POST(self) -> None:
        try:
            self._guard(mutation=True)
            parsed = urlsplit(self.path)
            if parsed.path not in ("/api/compare", "/api/sample"):
                raise StudioError("Endpoint tidak ditemukan.", 404)
            if self.headers.get("Transfer-Encoding"):
                raise StudioError("Transfer encoding tidak didukung.")
            try:
                length = int(self.headers.get("Content-Length", "-1"))
            except ValueError:
                raise StudioError("Content-Length tidak valid.") from None
            if not 0 <= length <= MAX_UPLOAD:
                raise StudioError("Ukuran gambar maksimal 12 MiB.", 413)
            if parsed.path == "/api/compare" and length == 0:
                raise StudioError("Pilih gambar terlebih dahulu.")
            if len(parsed.query) > 2048:
                raise StudioError("Parameter terlalu panjang.")
            query = parse_qs(parsed.query, max_num_fields=4)
            name = query.get("name", ["Untitled Signal"])[0]
            seed = query.get("seed", [None])[0]
            body = self.rfile.read(length)
            if len(body) != length:
                raise StudioError("Upload gambar tidak lengkap.")
            data = self.server.state.sample if parsed.path == "/api/sample" else body
            self._json(self.server.state.build(data, name, seed))
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as error:
            self._failure(error)


def serve(port: int = 8765, open_browser: bool = False) -> int:
    if not shutil.which("ffmpeg"):
        print("FFmpeg is required. Install it before starting Studio.")
        return 1
    if not 0 <= port <= 65535:
        print("Port must be between 0 and 65535.")
        return 1
    try:
        server = StudioServer(port)
    except OSError:
        print(f"Port {port} is unavailable. Try: studio --port 8766")
        return 1
    print(f"Sleetforge Studio: {server.origin}", flush=True)
    print("Local processing only. Export does not apply any desktop settings.", flush=True)
    print("Press Ctrl+C to stop; temporary previews will be removed.", flush=True)
    if open_browser:
        webbrowser.open(server.origin)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0
