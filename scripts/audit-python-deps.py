"""Query public PyPI vulnerability metadata for this interpreter's installed packages."""
import importlib.metadata
import json
import ssl
import urllib.error
import urllib.parse
import urllib.request


def main():
    # Use only the OS bundle already checked by check-tls-trust.py.
    context = ssl.create_default_context(cafile="/etc/ssl/certs/ca-certificates.crt")
    findings = False
    for package in sorted(importlib.metadata.distributions(), key=lambda item: item.metadata["Name"].lower()):
        name, version = package.metadata["Name"], package.version
        url = "https://pypi.org/pypi/{}/{}/json".format(urllib.parse.quote(name, safe=""), urllib.parse.quote(version, safe=""))
        try:
            with urllib.request.urlopen(url, context=context, timeout=20) as response:
                data = json.load(response)
        except (urllib.error.URLError, ValueError):
            print("INCOMPLETE: {} {}: metadata unavailable".format(name, version))
            findings = True
            continue
        vulnerabilities = [item for item in data.get("vulnerabilities", []) if not item.get("withdrawn")]
        if vulnerabilities:
            findings = True
            for item in vulnerabilities:
                print("AFFECTED: {} {}: {} {}; fixed in {}".format(name, version, item["id"],
                      ",".join(item.get("aliases", [])), ",".join(item.get("fixed_in", []))))
        else:
            print("No PyPI-reported advisories: {} {}".format(name, version))
    print("This checks PyPI's known advisories, not package authenticity or undisclosed vulnerabilities.")
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
