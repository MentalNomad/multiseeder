# Local Changelog

## Dependency Security Response (2026-10-22)

- Found and updated the project virtualenv's affected certifi and pip/vendored-certifi trust bundles. Ubuntu's OS CA package and the configured Windows Git CA bundle were already patched.
- Bootstrapped pip 26.2.2 from the Python security team's SHA256-pinned wheel, and verified a fresh certifi 2026.10.19 wheel against PyPI's digest. Subsequent setup downloads bypass caches.
- Added security minimums for certifi, idna, urllib3, and the virtualenv's setuptools after checking installed-package advisories.
- Added offline trust-store checks to setup/smoke, a public PyPI advisory checker, explicit online TLS probes, and seven trust-check regression tests.
- Recorded scope, package versions, verification, and PHP/TiDB applicability in docs/security/2026-10-22-dependency-response.md. No production credentials, DNS records, unrelated containers, or remote hosts were changed.

## Three-Network Integration And Review Fixes (2026-10-03)

- Added explicit uploader `--config`, config-relative dumps, and separate BTG/TBTG/NBTG service/timer instances. Default repo-root settings remain supported.
- Confirm DNS-only replacements before deletion; API errors now fail the job, and duplicate/proxied records are reconciled independently at normal and x9 names.
- Isolate selected credentials from SDK ambient legacy credentials, profiles, and header overrides; verify real SDK authentication headers offline.
- Replaced the invalid combined record-type filter with exact-name listing and local A/AAAA filtering; validate target hostnames before API access.
- Apply IP routability, protocol, and service-bit checks; x9 names contain only qualifying network+witness peers. Reject stale dumps and honor explicit zero CLI overrides.
- Publish crawler dumps atomically, allow service writes only to actual data directories, and use calendar timers for Persistent catch-up behavior.
- Release the startup mutex on config-error exits and require accepted version/verack before harvesting addresses.
- Pin the compatible SDK to 2.20.0; add offline uploader regressions and loopback wire tests. Document Free-plan setup and remaining crawler startup work.
- Record independent Astra Xhigh review and reconciliation in docs/reviews/2026-10-03-reconciliation.md.

## BTG Cloudflare-Mode Hardening

- Replaced the one-line build with a maintainable Makefile using PIE, stack protector, FORTIFY, full RELRO, and BIND_NOW hardening flags.
- Added build, smoke, Python environment setup, and grep-based security scripts under `scripts/`.
- Added small C++ validation helpers and applied them to configured listener/hostname values and HTTPS block explorer URLs.
- Hardened libcurl explorer requests with certificate verification, HTTPS-only protocols, no redirects, and request/connect timeouts.
- Enforced `min_peer_proto_version` before requesting addresses from a peer, so BTG configs do not harvest addresses from nodes below `v0.17.1` protocol `70016`.
- Added BTG mainnet, testnet, and notenet example settings with BTG magic bytes, ports, DNS seeds, and minimum peer protocol `70016`.
- Updated the Cloudflare uploader with scoped API token support, dry-run and quiet modes, safe seed dump parsing, IP validation, deduplication, max seed limits, and minimum viable replacement protection before deletions.
- Added a reproducible Python virtualenv workflow with `cf-uploader/requirements.txt`.
- Documented outbound-only Cloudflare deployment, firewall posture, systemd timer usage, and sanitizer testing in `docs/CLOUDFLARE_MODE_HARDENING.md`.
- Added example systemd service and timer files under `contrib/systemd/`.
