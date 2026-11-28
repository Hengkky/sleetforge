from __future__ import annotations

import contextlib
import http.client
import io
import json
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from sleetforge.cli import main
from sleetforge.studio import MAX_UPLOAD, StudioError, StudioServer, image_suffix, sample_image
from sleetforge.validate import validate_bundle


class StudioInputTests(unittest.TestCase):
    def test_image_signatures(self):
        self.assertEqual(image_suffix(sample_image()), ".png")
        self.assertEqual(image_suffix(b"\xff\xd8\xffrest"), ".jpg")
        self.assertEqual(image_suffix(b"RIFFabcdWEBP"), ".webp")
        for value in (b"", b"<svg></svg>", b"GIF89a", b"RIFFabcdWAVE"):
            with self.subTest(value=value), self.assertRaises(StudioError):
                image_suffix(value)

    def test_cli_dispatch(self):
        with patch("sleetforge.studio.serve", return_value=0) as serve:
            self.assertEqual(main(["studio", "--port", "8766", "--open"]), 0)
            serve.assert_called_once_with(8766, True)

    def test_missing_ffmpeg_is_reported(self):
        with patch("sleetforge.studio.shutil.which", return_value=None):
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(main(["studio"]), 1)
            self.assertIn("FFmpeg", output.getvalue())


@unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg is not installed")
class StudioHTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = StudioServer(0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        root = cls.server.state.root
        cls.server.server_close()
        if root.exists():
            raise AssertionError("Studio did not remove its temporary files")

    def request(self, method, path, body=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=35)
        try:
            connection.request(method, path, body=body, headers=headers or {})
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    def post(self, path="/api/sample?name=Studio%20Test", body=b"", headers=None):
        auth = {"Origin": self.server.origin, "X-Studio-Token": self.server.state.secret}
        if headers:
            auth.update(headers)
        return self.request("POST", path, body, auth)

    def test_static_assets_and_session_token(self):
        status, headers, body = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(self.server.state.secret.encode(), body)
        self.assertNotIn(b"__STUDIO_TOKEN__", body)
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertEqual(headers["Cache-Control"], "no-store")
        for path in ("/style.css", "/app.js", "/favicon.svg", "/sample.png"):
            with self.subTest(path=path):
                self.assertEqual(self.request("GET", path)[0], 200)

    def test_rejects_foreign_hosts_and_origins(self):
        for headers in ({"Host": "evil.test"}, {"Sec-Fetch-Site": "cross-site"}):
            with self.subTest(headers=headers):
                self.assertEqual(self.request("GET", "/", headers=headers)[0], 403)
        for headers in ({"Origin": "https://evil.test"}, {"X-Studio-Token": "wrong"}, {"Origin": "null"}):
            with self.subTest(headers=headers):
                self.assertEqual(self.post(headers=headers)[0], 403)
        self.assertEqual(self.request("POST", "/api/sample", b"")[0], 403)

    def test_request_size_and_protocol_limits(self):
        for headers, expected in (
            ({"Content-Length": str(MAX_UPLOAD + 1)}, 413),
            ({"Content-Length": "-1"}, 413),
            ({"Content-Length": "bad"}, 400),
            ({"Transfer-Encoding": "chunked"}, 400),
        ):
            with self.subTest(headers=headers):
                self.assertEqual(self.post(headers=headers)[0], expected)
        self.assertEqual(self.post("/api/compare")[0], 400)

    def test_sample_compare_and_export_valid_bundles(self):
        status, _, body = self.post()
        self.assertEqual(status, 200, body)
        payload = json.loads(body)
        self.assertEqual([v["id"] for v in payload["variants"]], ["source", "icy", "ember"])
        self.assertEqual(self.request("GET", payload["image"])[1]["Content-Type"], "image/jpeg")
        for variant in payload["variants"]:
            self.assertGreaterEqual(variant["contrast"], 4.5)
            status, headers, data = self.request("GET", variant["export"])
            self.assertEqual(status, 200)
            self.assertEqual(headers["Content-Type"], "application/zip")
            self.assertRegex(headers["Content-Disposition"], r'filename="studio-test-.*\.zip"')
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                self.assertEqual(len(archive.namelist()), 10)
                self.assertFalse(any(re.search(r"\.(png|jpg|webp)$", name) for name in archive.namelist()))
                with tempfile.TemporaryDirectory() as temporary:
                    archive.extractall(temporary)
                    self.assertFalse(validate_bundle(Path(temporary) / "studio-test"))
            self.assertIn(b"<svg", self.request("GET", variant["preview"])[2])

    def test_upload_and_seed_lock(self):
        status, _, body = self.post("/api/compare?name=Locked&seed=%2370c8cf", sample_image())
        self.assertEqual(status, 200, body)
        variants = json.loads(body)["variants"]
        self.assertEqual({variant["seed"] for variant in variants}, {"#70C8CF"})
        self.assertEqual(len({variant["palette"]["primary"] for variant in variants}), 1)

    def test_jpeg_upload_does_not_overwrite_its_input(self):
        result = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", "pipe:0", "-frames:v", "1", "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1"],
            input=sample_image(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, timeout=30,
        )
        status, _, body = self.post("/api/compare?name=JPEG", result.stdout)
        self.assertEqual(status, 200, body)
        job_id = json.loads(body)["id"]
        directory = self.server.state.jobs[job_id].directory
        self.assertFalse((directory / "upload.jpg").exists())
        self.assertTrue((directory / "wallpaper.jpg").is_file())

    def test_invalid_inputs_and_failures_leave_no_new_job(self):
        for path, data in (
            ("/api/compare?name=Bad", b"<svg/>"),
            ("/api/compare?name=Bad", b"\x89PNG\r\n\x1a\nnot-an-image"),
            ("/api/sample?name=Bad%0AName", b""),
            ("/api/sample?seed=nothex", b""),
            ("/api/sample?name=" + "x" * 49, b""),
        ):
            with self.subTest(path=path):
                before = set(self.server.state.root.iterdir())
                status, _, body = self.post(path, data)
                self.assertEqual(status, 400, body)
                self.assertIn("error", json.loads(body))
                self.assertEqual(before, set(self.server.state.root.iterdir()))

    def test_render_failure_cleans_partial_job(self):
        before = set(self.server.state.root.iterdir())
        with patch("sleetforge.studio.render_theme", side_effect=OSError("disk full")):
            status, _, body = self.post()
        self.assertEqual(status, 500)
        self.assertIn("error", json.loads(body))
        self.assertEqual(before, set(self.server.state.root.iterdir()))

    def test_webp_upload_is_supported(self):
        result = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", "pipe:0", "-frames:v", "1", "-f", "webp", "pipe:1"],
            input=sample_image(), stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, timeout=30,
        )
        status, _, body = self.post("/api/compare?name=WebP", result.stdout)
        self.assertEqual(status, 200, body)

    def test_missing_artifacts_and_traversal(self):
        for path in ("/../studio.py", "/api/jobs/" + "a" * 32 + "/icy.zip", "/api/jobs/../../studio.py"):
            with self.subTest(path=path):
                self.assertEqual(self.request("GET", path)[0], 404)

    def test_expired_sessions_are_removed(self):
        status, _, body = self.post()
        self.assertEqual(status, 200)
        payload = json.loads(body)
        job = self.server.state.jobs[payload["id"]]
        job.created -= 3601
        self.assertEqual(self.request("GET", payload["image"])[0], 404)
        self.assertFalse(job.directory.exists())

    def test_job_limit_evicts_old_bundles(self):
        with patch("sleetforge.studio.MAX_JOBS", 1):
            first = json.loads(self.post()[2])
            second = json.loads(self.post()[2])
            self.assertNotEqual(first["id"], second["id"])
            self.assertEqual(len(self.server.state.jobs), 1)
            self.assertEqual(self.request("GET", first["image"])[0], 404)

    def test_busy_worker_limit(self):
        workers = self.server.state.workers
        workers.acquire()
        workers.acquire()
        try:
            self.assertEqual(self.post()[0], 429)
        finally:
            workers.release()
            workers.release()

    def test_occupied_port_reports_without_traceback(self):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(["studio", "--port", str(self.server.server_port)]), 1)
        self.assertIn("unavailable", output.getvalue())
