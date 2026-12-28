import hashlib
import unittest
from unittest.mock import patch, MagicMock
from verify_live import check_bytes, check_html, load_manifest, verify, PUBLIC_URL, BrowserExportCapture
from benchmark_live import enforce


class VerifyTests(unittest.TestCase):
    def test_hash_and_size(self):
        m = {"bytes": 3, "sha256": hashlib.sha256(b"abc").hexdigest()}
        self.assertEqual(check_bytes("test", b"abc", m), m)
        for content in (b"abcd", b"xyz"):
            with self.assertRaises(ValueError):
                check_bytes("test", content, m)

    def test_identity(self):
        source = "a" * 40
        html = f'<meta name="rhythmstar-source" content="{source}">'.encode()
        check_html(html, source)
        for wrong in (b"", html + html):
            with self.assertRaises(ValueError):
                check_html(wrong, source)
        with self.assertRaises(ValueError):
            check_html(html, "b" * 40)

    def test_manifest_and_file_fail_closed(self):
        raw, m = load_manifest()
        with patch("verify_live.fetch", return_value=b"wrong"):
            with self.assertRaisesRegex(ValueError, "live manifest"):
                verify(raw, m)
        with patch("verify_live.fetch", side_effect=[raw, b"wrong"]):
            with self.assertRaisesRegex(ValueError, "actual bytes"):
                verify(raw, m)

    def test_browser_capture_fails_closed(self):
        page = MagicMock()
        page.url = PUBLIC_URL
        _, m = load_manifest()
        page.locator.return_value.get_attribute.return_value = m["source_commit"]
        capture = BrowserExportCapture(page, PUBLIC_URL)
        with self.assertRaisesRegex(AssertionError, "missing or unfinished"):
            capture.verify(page, m)
        for name in ("index.js", "index.pck", "index.wasm"):
            capture._response({"requestId": name, "response": {"url": PUBLIC_URL + name, "status": 200}})
            capture.finished.add(name)
        capture.session.send.return_value = {"body": "bogus", "base64Encoded": False}
        with self.assertRaisesRegex(ValueError, "actual bytes"):
            capture.verify(page, m)

    def test_perf_gate(self):
        def sample(p95=20, samples=100, cold=1000):
            return dict(cold_ready_ms=cold, warm_ready_ms=1000,
                        menu_raf=dict(p95_ms=p95,samples=samples),
                        play_raf=dict(p95_ms=p95,samples=samples))
        enforce([sample()]*3, [sample()]*3)
        for bad in (sample(p95=51), sample(samples=9), sample(cold=60001)):
            with self.assertRaises(AssertionError):
                enforce([sample()]*3, [bad]*3)


if __name__ == "__main__":
    unittest.main()
