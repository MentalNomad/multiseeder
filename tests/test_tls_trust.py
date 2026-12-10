import contextlib
import importlib.util
import io
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

spec = importlib.util.spec_from_file_location("tls_trust_check", Path(__file__).resolve().parents[1] / "scripts/check-tls-trust.py")
trust = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trust)


class TLSChecks(unittest.TestCase):
    def check_certificates(self, names, binary=b"unrelated-root"):
        context = MagicMock()
        certificates = [{"subject": ((("commonName", name),),)} for name in names]
        context.get_ca_certs.side_effect = lambda binary_form=False: [binary] if binary_form and certificates else certificates
        with patch.object(trust.ssl, "SSLContext", return_value=context), contextlib.redirect_stdout(io.StringIO()):
            trust.check_bundle("fixture", "fixture.pem")

    def test_affected_names_and_empty_bundles_are_rejected(self):
        for names in (["emSign ECC Root CA - G3"], ["AAA Certificate Services"], []):
            with self.subTest(names=names), self.assertRaises(ValueError):
                self.check_certificates(names)

    def test_unaffected_roots_are_accepted(self):
        self.check_certificates(["Unaffected test root"])

    def test_fingerprint_blocks_renamed_root(self):
        with patch.object(trust.hashlib, "sha256", return_value=SimpleNamespace(hexdigest=lambda: trust.EMSIGN_G3_SHA256)):
            with self.assertRaises(ValueError):
                self.check_certificates(["Different name"])

    def test_old_pip_is_rejected_before_checking_certifi(self):
        with patch.object(trust.importlib.metadata, "version", return_value="26.1"):
            with self.assertRaisesRegex(ValueError, "pip"):
                trust.check_python_bundles()

    def test_old_app_or_vendored_certifi_is_rejected(self):
        for old in ("certifi", "pip._vendor.certifi"):
            def imported(name):
                return SimpleNamespace(__version__="2026.4.22" if name == old else "2026.10.19", where=lambda: "fixture.pem")
            with self.subTest(old=old), patch.object(trust.importlib.metadata, "version", return_value="26.2.2"):
                with patch.object(trust.importlib, "import_module", side_effect=imported), patch.object(trust, "check_bundle"):
                    with self.assertRaises(ValueError):
                        trust.check_python_bundles()

    def test_patched_versions_check_both_bundles(self):
        module = SimpleNamespace(__version__="2026.10.19", where=lambda: "fixture.pem")
        with patch.object(trust.importlib.metadata, "version", return_value="26.2.2"):
            with patch.object(trust.importlib, "import_module", return_value=module), patch.object(trust, "check_bundle") as check:
                trust.check_python_bundles()
                self.assertEqual(check.call_count, 2)

    def test_malformed_version_fails_closed(self):
        with self.assertRaises(ValueError):
            trust.version_tuple("26.2.2rc1")


if __name__ == "__main__":
    unittest.main()
