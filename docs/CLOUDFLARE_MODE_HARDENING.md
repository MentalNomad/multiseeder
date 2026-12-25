# Cloudflare Mode Hardening

This deployment does not require exposing UDP/TCP 53 from the multiseeder host.
Cloudflare answers DNS queries.
The multiseeder host only needs outbound access to:

- BTG peer ports for the configured networks: mainnet `8338`, testnet `18338`, and notenet `28338`
- HTTPS/443 to the Cloudflare API
- HTTPS/443 to configured block explorers, if used

Do not grant `CAP_NET_BIND_SERVICE` for Cloudflare-only deployments. The built-in authoritative DNS server is not part of this deployment path.

## BTG Defaults

For the complete Free-plan zone, token, config, and instance-timer workflow, follow [BTG Three-Network Deployment](BTG_THREE_NETWORKS.md). Use a registered domain as the zone; separate subdomain zones require Cloudflare Enterprise.

Example BTG settings are provided in:

- `Settings/BTG.mainnet.settings.conf`
- `Settings/BTG.testnet.settings.conf`
- `Settings/BTG.notenet.settings.conf`

Each uses protocol `70016`, sets `min_peer_proto_version="70016"`, and uses BTG network magic and P2P ports. The crawler will not request or store addresses from peers below this minimum version.

## Cloudflare Credentials

Prefer a scoped Cloudflare API token with only the target zone and DNS edit permissions.

Credential lookup order:

1. `CLOUDFLARE_API_TOKEN` environment variable
2. `cf_api_token` in `settings.conf`
3. legacy `cf_username` plus `cf_api_key`

Do not commit credentials. For systemd, put the token in `/etc/multiseeder/cloudflare.env`:

```bash
CLOUDFLARE_API_TOKEN=...
```

## Python Environment

Update the Linux host's `ca-certificates` package before setup. Python 3.10+ is required by the patched pip bootstrap. The setup script checks the OS bundle, securely bootstraps pip >=26.2.2 using the Python security team's SHA256-pinned wheel, and enforces patched dependency minimums, including certifi >=2026.10.19. Updating certifi alone does not update pip's separate vendored CA bundle.

```bash
sudo apt-get install python3 python3-venv python3-pip
./scripts/setup-python-env.sh
. .venv/bin/activate
python cf-uploader/seeder.py --dry-run
```

Run `python scripts/check-tls-trust.py` for offline OS/application/pip CA-store checks. `python scripts/audit-python-deps.py` queries public PyPI advisory metadata for installed packages; it does not prove package authenticity or the absence of undisclosed vulnerabilities. `python scripts/probe-tls-trust.py` explicitly performs online positive/negative TLS probes against PyPI and the incident's two public demonstration hosts. These online checks are not part of smoke tests and do not use Cloudflare credentials. See [the October 2026 security response](security/2026-10-22-dependency-response.md).

Use `--quiet` for cron or systemd logs. The updater refuses to delete stale Cloudflare records unless the replacement candidate list has at least three seeds by default.

Use `--config` to select each network explicitly. A relative `cf_seed_dump` then resolves beside that config, with `--allow-external-seed-dump` required outside the repo. Adds must be confirmed before deletion, and API failures exit nonzero. Dumps older than two hours fail closed. The instance timers in `contrib/systemd/` provide separate BTG, TBTG, and NBTG runs.

## Suggested Firewall Policy

Replace `<your-admin-ip>` before enabling:

```bash
sudo ufw default deny incoming
sudo ufw default allow outgoing
sudo ufw allow from <your-admin-ip> to any port 22 proto tcp
sudo ufw enable
sudo ufw status verbose
```

## Local Checks

```bash
./scripts/build-check.sh
./scripts/setup-python-env.sh
./scripts/smoke-test.sh
. .venv/bin/activate
python cf-uploader/seeder.py --dry-run
```

For sanitizer testing only:

```bash
make clean
make CXXFLAGS="-std=c++11 -O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer -Wall -Wextra -Wno-unused-parameter -Wno-sign-compare -Wno-reorder -Wno-comment" \
     LDFLAGS="-fsanitize=address,undefined"
```

Do not ship sanitizer binaries to production.
