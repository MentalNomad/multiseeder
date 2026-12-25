# BTG Three-Network Deployment

Use your registered domain with Cloudflare Free as its authoritative DNS provider. Keep the domain registered with your current registrar. These instructions use `example.org`; replace it with your domain. No live Cloudflare changes were made by the development checks.

## Cloudflare Zone And Token

1. Add the registered domain to Cloudflare and choose Free. Check the imported records, including mail and existing site records, before switching nameservers.
2. At your registrar, replace the domain's nameservers with the two Cloudflare nameservers assigned to the zone. Wait until Cloudflare shows the zone as Active. If DNSSEC is currently enabled, follow Cloudflare's migration instructions for the old DS record before changing nameservers.
3. Use normal hostnames within that zone: `mainnet.seed.example.org`, `testnet.seed.example.org`, and `notenet.seed.example.org`. Do not add an NS delegation at `seed`. The updater will create DNS-only A/AAAA records at those names and their `x9` variants.
4. In My Profile -> API Tokens -> Create Token -> Create Custom Token, grant `Zone / DNS / Edit` and `Zone / Zone / Read`. Under Zone Resources, include only this registered domain's zone.
5. Store the token on the Linux host in `/etc/multiseeder/cloudflare.env` as `CLOUDFLARE_API_TOKEN=...`. Create the directory with `sudo install -d -m 0750 /etc/multiseeder`, create/edit the file with `sudoedit`, and set `sudo chmod 0600 /etc/multiseeder/cloudflare.env`. Root owns the file; systemd reads it before switching to the service user. Do not paste a token into shell command arguments, logs, or Git.

The token authorizes DNS edits across this entire zone, even though the application targets only the configured seed names. Cloudflare's independently managed subdomain-zone setup requires Enterprise; Free does not provide that isolation boundary. See [full-zone setup](https://developers.cloudflare.com/dns/zone-setups/full-setup/) and [subdomain availability](https://developers.cloudflare.com/dns/zone-setups/subdomain-setup/).

## Linux Layout

Build/install the reviewed branch under `/opt/multiseeder` and run `./scripts/setup-python-env.sh` there. Keep code and the virtual environment owned by the administrator; the service account only needs writable crawler data directories.

Before setup, update the host's system CA package (`sudo apt-get update` and `sudo apt-get install --only-upgrade ca-certificates` on Ubuntu/Debian). Use Python 3.10+. Both the application certifi bundle and pip's separate bundled certificates need the October 2026 eMudhra fix; the setup script enforces this. Existing deployments should rerun setup and restart the relevant services. Details and verified local results are in [the dependency security response](security/2026-10-22-dependency-response.md).

```bash
sudo useradd --system --home-dir /nonexistent --shell /usr/sbin/nologin multiseed
sudo install -d -o multiseed -g multiseed -m 0750 \
  /usr/local/sDNS.BTG /usr/local/sDNS.TBTG /usr/local/sDNS.NBTG
sudo install -o root -g multiseed -m 0640 Settings/BTG.mainnet.settings.conf /usr/local/sDNS.BTG/settings.conf
sudo install -o root -g multiseed -m 0640 Settings/BTG.testnet.settings.conf /usr/local/sDNS.TBTG/settings.conf
sudo install -o root -g multiseed -m 0640 Settings/BTG.notenet.settings.conf /usr/local/sDNS.NBTG/settings.conf
```

Skip `useradd` if that account already exists. Edit each config with `sudoedit` and set `cf_domain="example.org"`. Defaults map as follows:

| Instance | Config directory | P2P port | cf_domain_prefix | Published hostname |
| --- | --- | --- | --- | --- |
| BTG | /usr/local/sDNS.BTG | 8338 | mainnet.seed | mainnet.seed.example.org |
| TBTG | /usr/local/sDNS.TBTG | 18338 | testnet.seed | testnet.seed.example.org |
| NBTG | /usr/local/sDNS.NBTG | 28338 | notenet.seed | notenet.seed.example.org |

Leave `cf_seed_dump="dnsseed.dump"`, blank credentials, `nDnsThreads="0"`, and blank `ns`/`host`. The crawler discovers the three directories; the updater's explicit config resolves the dump beside each config. External dump access is opted into by the provided instance unit.

Keep the crawler host closed to inbound UDP/TCP 53. Allow outbound BTG peer connections, HTTPS to Cloudflare, and ordinary resolver access. No bind-service capability is needed.

## Verify Before Publishing

The existing crawler still initializes ncurses. Confirm its service startup and data writes on your Linux host before enabling production publication; a headless mode and deployed systemd startup test remain open review work. Run the crawler interactively as the service user for initial collection if necessary. Preserve any existing databases before an upgrade. The first dump is written after about 100 seconds; later intervals grow to about 53 minutes.

For every network, review a populated offline plan:

```bash
for network in BTG TBTG NBTG; do
  sudo -u multiseed /opt/multiseeder/.venv/bin/python /opt/multiseeder/cf-uploader/seeder.py \
    --config "/usr/local/sDNS.$network/settings.conf" --allow-external-seed-dump --dry-run
done
```

Dry-run never instantiates the API client, including when credentials are present. It prints desired DNS-only records and the conditional cleanup policy. It cannot name exact stale Cloudflare records without an online read.

The uploader accepts only globally routable IPv4/IPv6 addresses marked good, with matching port, required service flags and configured minimum protocol. Each hostname defaults to at most 25 final records. `x9` requires service bits `0x9`; a smaller flagged pool is expected. Existing records are retained when replacing them would leave fewer than three candidates. A dump older than 7200 seconds is rejected. `--min-replacement-seeds 0` and `--max-dump-age-seconds 0` explicitly disable those protections; do so only as a deliberate operator choice.

Adds and DNS-only proxy repairs happen before a confirming API read and deletions. An API failure exits nonzero; retrying converges without deleting old records on an add failure. Temporary overlap may exceed the final 25-record cap. Concurrent manual runs for the same hostname should be avoided; systemd prevents overlapping runs of the same instance.

## Install And Activate Instance Timers

```bash
sudo install -m 0644 contrib/systemd/multiseed-cloudflare@.service /etc/systemd/system/
sudo install -m 0644 contrib/systemd/multiseed-cloudflare@.timer /etc/systemd/system/
sudo systemctl daemon-reload
```

Once dumps and offline plans are satisfactory, perform one live mainnet update and inspect DNS before scheduling all networks:

```bash
sudo systemctl start multiseed-cloudflare@BTG.service
sudo journalctl -u multiseed-cloudflare@BTG.service --no-pager -n 30
dig mainnet.seed.example.org A
dig mainnet.seed.example.org AAAA
```

Then explicitly test the other two services. If they succeed, enable the timers:

```bash
sudo systemctl start multiseed-cloudflare@TBTG.service multiseed-cloudflare@NBTG.service
sudo systemctl enable --now multiseed-cloudflare@BTG.timer multiseed-cloudflare@TBTG.timer multiseed-cloudflare@NBTG.timer
systemctl list-timers 'multiseed-cloudflare@*'
```

Timers run on a calendar every 30 minutes, with a small random delay and catch-up after downtime. Do not also enable the non-instance legacy timer or a cron updater targeting these hostnames. Small testnet/notenet populations may need an explicitly chosen lower minimum; leave their timers disabled until the offline plans and candidate pool are understood.

Installing `contrib/systemd/multiseed.service` is a separate crawler deployment step, pending the ncurses/startup verification noted above. Its writable paths now match all three data directories. Neither API credentials nor actual Cloudflare zone activation is checked by offline tests.
