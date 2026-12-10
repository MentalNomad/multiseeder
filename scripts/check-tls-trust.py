"""Offline eMudhra incident checks for the Linux deployment and its virtualenv."""
import argparse
import hashlib
import importlib
import importlib.metadata
import re
import ssl
from pathlib import Path


BLOCKED_ROOT_NAMES = {"emSign ECC Root CA - G3", "AAA Certificate Services"}
EMSIGN_G3_SHA256 = "86a1ecba089c4a8d3bbe2734c612ba341d813e043cf9e8a862cd5c57a36bbe6b"


def version_tuple(value):
    if not re.fullmatch(r"\d+(?:\.\d+)*", value):
        raise ValueError("Unrecognized package version")
    return tuple(int(part) for part in value.split("."))


def check_bundle(label, filename):
    bundle = Path(filename)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_verify_locations(cafile=str(bundle))
    certificates = context.get_ca_certs()
    fingerprints = {hashlib.sha256(cert).hexdigest() for cert in context.get_ca_certs(binary_form=True)}
    names = {value for cert in certificates for rdn in cert["subject"]
             for key, value in rdn if key == "commonName"}
    if not certificates or BLOCKED_ROOT_NAMES & names or EMSIGN_G3_SHA256 in fingerprints:
        raise ValueError("{} contains an incident-affected trust anchor or no CA certificates".format(label))
    print("PASS: {} bundle excludes incident-affected roots ({} CAs)".format(label, len(certificates)))


def check_python_bundles():
    if version_tuple(importlib.metadata.version("pip")) < (26, 2, 2):
        raise ValueError("Upgrade virtualenv pip to >=26.2.2; it has a separate vendored CA store")
    for module_name in ("certifi", "pip._vendor.certifi"):
        module = importlib.import_module(module_name)
        if version_tuple(module.__version__) < (2026, 10, 19):
            raise ValueError("Upgrade {} to certifi >=2026.10.19".format(module_name))
        check_bundle(module_name, module.where())


def main(argv=None):
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("--system-only", action="store_true", help="check OS bundle before bootstrapping pip")
    arguments.add_argument("--system-bundle", default="/etc/ssl/certs/ca-certificates.crt")
    args = arguments.parse_args(argv)
    try:
        check_bundle("OS", args.system_bundle)
        if not args.system_only:
            check_python_bundles()
    except (ValueError, OSError, ImportError, NotImplementedError, importlib.metadata.PackageNotFoundError) as exc:
        print("FAIL: {}. Update the OS ca-certificates package and run scripts/setup-python-env.sh.".format(exc))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
