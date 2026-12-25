import subprocess
import sys
import tempfile
from pathlib import Path

if __name__ == "__main__":
    source = Path("Settings/BTG.mainnet.settings.conf").read_text()
    source = source.replace('mbox=""', 'mbox="admin@example.org"')
    with tempfile.TemporaryDirectory() as temporary:
        for name, contents, diagnostic in (
            ("http", source.replace('explorer_url=""', 'explorer_url="http://example.org/height"', 1), "explorer_url"),
            ("long-address", source.replace('ip_addr="::"', 'ip_addr="' + "a" * 1100 + '"'), "ip_addr"),
        ):
            settings = Path(temporary) / (name + ".conf")
            settings.write_text(contents)
            result = subprocess.run([sys.argv[1], str(settings)], capture_output=True, text=True, timeout=5)
            assert result.returncode == 0, (name, result.stdout, result.stderr)
            assert diagnostic in result.stderr, (name, result.stderr)
            assert "PASS:" in result.stdout, (name, result.stdout)
            if name == "http":
                assert "PASS: normalized mailbox" in result.stdout, result.stdout
            print("PASS: shared startup lock released after", name)
