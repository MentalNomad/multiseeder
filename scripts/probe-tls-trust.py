"""Online incident probes: public PyPI control and two eMudhra demonstration hosts."""
import os
import subprocess

import requests
from pip._vendor import requests as pip_requests


CONTROL = "https://pypi.org/simple/certifi/"
REJECT = ("https://dv-g3b-emudhra.we-have-a-problem.com/",
          "https://dv-g3b-aaa-emudhra.we-have-a-problem.com/")


def curl_probe(url, reject):
    result = subprocess.run(["curl", "-q", "--proto", "=https", "--connect-timeout", "10",
                             "--max-time", "20", "--head", "--silent", "--show-error",
                             "--output", os.devnull, url], capture_output=True, timeout=25)
    return result.returncode == (60 if reject else 0)


def requests_probe(module, url, reject):
    try:
        with module.get(url, timeout=(10, 20), stream=True, allow_redirects=False):
            return not reject
    except module.exceptions.SSLError as exc:
        return reject and "CERTIFICATE_VERIFY_FAILED" in str(exc)
    except module.exceptions.RequestException:
        return False


def main():
    ok = True
    clients = (("system curl", curl_probe),
               ("uploader requests", lambda url, reject: requests_probe(requests, url, reject)),
               ("pip vendored requests", lambda url, reject: requests_probe(pip_requests, url, reject)))
    for name, probe in clients:
        for url, reject in ((CONTROL, False), *((url, True) for url in REJECT)):
            try:
                passed = probe(url, reject)
            except (OSError, subprocess.SubprocessError):
                passed = False
            print("{}: {} {} {}".format("PASS" if passed else "FAIL/INCOMPLETE", name,
                  "rejects" if reject else "verifies", url))
            ok = ok and passed
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
