"""Run the uploader with the three shipped BTG examples and synthetic dumps."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
NETWORKS = (("mainnet", 8338), ("testnet", 18338), ("notenet", 28338))


class BTGCommandLineTests(unittest.TestCase):
    @unittest.skipUnless((ROOT / ".git").exists() and shutil.which("git"), "requires a Git checkout")
    def test_examples_are_tracked(self):
        # An untracked local example can make the dry run pass but disappear from a clone.
        tracked = subprocess.check_output(
            ["git", "ls-files", "--", "Settings/"], cwd=ROOT, text=True
        ).splitlines()
        for network, _ in NETWORKS:
            with self.subTest(network=network):
                self.assertIn(f"Settings/BTG.{network}.settings.conf", tracked)

    def test_example_dry_runs(self):
        for network, port in NETWORKS:
            with self.subTest(network=network), tempfile.TemporaryDirectory() as directory:
                sample = ROOT / "Settings" / f"BTG.{network}.settings.conf"
                config = Path(directory) / "settings.conf"
                config.write_text(sample.read_text().replace('cf_domain=""', 'cf_domain="example.org"'))
                endpoints = ("8.8.8.8", "[2606:4700:4700::1111]", "224.0.0.1", "[ff02::1]")
                (config.parent / "dnsseed.dump").write_text("".join(
                    f'{address}:{port} 1 1700000000 99% 99% 99% 99% 99% 500000 00000009 70016 "/BTG/"\n'
                    for address in endpoints
                ))
                plan = subprocess.run(
                    [sys.executable, "-S", str(ROOT / "cf-uploader/seeder.py"), "--dry-run",
                     "--config", str(config), "--allow-external-seed-dump"],
                    env={"HOME": directory, "PATH": os.defpath, "PYTHONDONTWRITEBYTECODE": "1"},
                    cwd=directory, capture_output=True, text=True, timeout=15, check=True,
                ).stdout
                records = [line for line in plan.splitlines() if line.startswith("would ensure")]
                expected = [
                    f"would ensure DNS-only {kind} {prefix}{network}.seed.example.org {address}"
                    for prefix in ("", "x9.")
                    for kind, address in (("A", "8.8.8.8"), ("AAAA", "2606:4700:4700::1111"))
                ]
                self.assertEqual(records, expected)
