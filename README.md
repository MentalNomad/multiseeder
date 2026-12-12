# BTG multiseeder

This is a local three-network candidate based on [dbkeys/multiseeder master](https://github.com/dbkeys/multiseeder/commit/e3c14e909398238d50ce121ef97dfb818bc768ec) at `e3c14e909398238d50ce121ef97dfb818bc768ec`. The upstream commit title uses `v0.1.1.1.jt`, the program displays `0.1.1.1.multi.jt`, and there is no corresponding Git tag. Use this BTG checkout to get the examples, tests and updated uploader.

**Scope** ΓÇö Linux builds, mock peers and offline upload plans. The crawler still initializes ncurses. Headless systemd startup, data directory ownership and persistence, real peer discovery, Cloudflare writes and DNS propagation require separate validation. This candidate has no verified production deployment.

## Build and test

Use Linux with GNU Make, g++, binutils, Boost, OpenSSL, libcurl, libconfig++, ncurses and Python 3.10 or newer. On Ubuntu 22.04 install the development packages with

```sh
sudo apt-get install build-essential binutils libboost-dev libssl-dev libcurl4-openssl-dev libconfig++-dev libncurses-dev python3 python3-venv
```

From this checkout run

```sh
make -j4
./multiseed --help
python3 cf-uploader/seeder.py --help
python3 -m unittest discover -s tests -p 'test_btg_cli.py'
```

The CLI tests use the three shipped examples with temporary dumps and the reserved domain `example.org`. They need no installed Cloudflare SDK or credentials.

For the complete suite, prepare the project virtual environment once with `./scripts/setup-python-env.sh` (downloads dependencies, including the pinned `cloudflare==2.20.0`). Then run

```sh
./scripts/smoke-test.sh
```

Smoke rebuilds the crawler, checks PIE, RELRO and BIND_NOW, and exercises loopback peers and two startup error paths. **Without `.venv`, smoke skips Python checks.** With it, the suite checks trust bundles, compiles the uploader and runs Python tests using fake records and the SDK offline. No live API calls are required.

## BTG usage

| Network | Example | Crawler directory | Peer port |
| --- | --- | --- | --- |
| Mainnet | [BTG](Settings/BTG.mainnet.settings.conf) | `/usr/local/sDNS.BTG` | 8338 |
| Testnet | [TBTG](Settings/BTG.testnet.settings.conf) | `/usr/local/sDNS.TBTG` | 18338 |
| Notenet | [NBTG](Settings/BTG.notenet.settings.conf) | `/usr/local/sDNS.NBTG` | 28338 |

Each example sets 36 crawler threads, minimum peer protocol 70016 and zero built-in DNS threads. The protocol field cannot verify a peer's exact software release. The crawler scans `/usr/local/sDNS.<ticker>/settings.conf`. A repository-root file is only the uploader's legacy default.

Follow the [three-network guide](docs/BTG_THREE_NETWORKS.md) for layout and permissions. Use a separate copy of each example named `settings.conf` in its own directory. Set its `cf_domain` before planning. Running `./multiseed` in a terminal starts network activity for discovered configurations. It writes each network's `dnsseed.dump` alongside its settings.

To inspect a populated dump **offline**, run the uploader once per network, for example

```sh
python3 cf-uploader/seeder.py --config /usr/local/sDNS.BTG/settings.conf --allow-external-seed-dump --dry-run
```

Relative dump paths resolve beside the selected config. A missing dump produces a no-op message and exit code zero. Verify that a plan actually lists candidates. The default age limit is two hours. Normal names require the network service bit and `x9` also requires witness. Each desired list defaults to 25 entries. The default minimum of three protects against deleting stale records with too few replacements. A dry run cannot know existing DNS records.

Omitting `--dry-run` allows live record changes. The uploader uses a scoped token and confirms DNS-only replacements before cleanup. Consult the [three-network guide](docs/BTG_THREE_NETWORKS.md) and [Cloudflare mode notes](docs/CLOUDFLARE_MODE_HARDENING.md) before using the instance services. The pinned SDK is legacy and its migration is outside this review.

## Crawler options

The inherited help lists options whose assignments are disabled in this build. Set host, nameserver, mailbox, thread counts, listen address and port in **each network's configuration**. The `-h`, `-n`, `-m`, `-t`, `-d`, `-a` and `-p` switches do not override them. The built-in authoritative mode and generic setup examples are outside this BTG Cloudflare review. See [local changes](CHANGELOG.local.md) for the integration history.

## Features

- Regularly revisits known nodes to check their availability
- [Cloudflare](https://www.cloudflare.com/) DNS integration
- Block explorer integration (including support for a 2nd failover explorer)
- Keep a running list of all nodes in the network or only show nodes that are above a certain version
- Bans/Unlists nodes after enough failures, or bad behaviour
- Keeps statistics over (exponential) windows of 2 hours, 8 hours, 1 day and 1 week, to base decisions on
- Very low memory (a few tens of megabytes) and cpu requirements
- Run multiple crawlers at the same time (36 threads in each BTG example)
- Force connections to IPv4 or IPv6 only if desired
- Customizable options via configuration file

## Source backup scope

This source snapshot is based on reviewed candidate 539b9f628b9f09ed7919cf6111a5ee96286b29f0. Host-specific settings, runtime files and internal review records are excluded. Apply your own verified seed settings from the example schema. No release or deployment is implied.
