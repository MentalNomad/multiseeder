import argparse
import logging
import ipaddress
import sys
import time
from pathlib import Path

import cf
import config
import errors
import parser

DEFAULT_MAX_SEEDS = 25
DEFAULT_MIN_REPLACEMENT_SEEDS = 3
logger = logging.getLogger(__name__)


def _int_config(configuration, key, default):
    return int(configuration.get(key, "") or default)


def main(argv=None):
    arg_parser = argparse.ArgumentParser(description="Update one network's Cloudflare DNS seeds.")
    arg_parser.add_argument("--config", type=Path, help="network settings.conf; relative dump paths resolve beside this file")
    arg_parser.add_argument("--dry-run", action="store_true", help="print desired records and cleanup policy without contacting Cloudflare")
    arg_parser.add_argument("--quiet", action="store_true", help="log only warnings and errors")
    arg_parser.add_argument("--allow-external-seed-dump", action="store_true", help="explicitly allow dumps outside the repository")
    arg_parser.add_argument("--max-seeds", type=int, help="maximum final records per hostname (default 25)")
    arg_parser.add_argument("--min-replacement-seeds", type=int, help="minimum candidates before deletion (default 3; zero explicitly disables)")
    arg_parser.add_argument("--max-dump-age-seconds", type=int, help="maximum dump age (default 7200; zero disables)")
    args = arg_parser.parse_args(argv)
    logging.basicConfig(stream=sys.stdout, level=logging.WARNING if args.quiet else logging.INFO,
                        format="%(levelname)s: %(message)s")

    try:
        configuration = config.read_local_config(args.config)
        max_seeds = args.max_seeds if args.max_seeds is not None else _int_config(configuration, "cf_max_seeds", DEFAULT_MAX_SEEDS)
        minimum = args.min_replacement_seeds if args.min_replacement_seeds is not None else _int_config(configuration, "cf_min_replacement_seeds", DEFAULT_MIN_REPLACEMENT_SEEDS)
        max_age = args.max_dump_age_seconds if args.max_dump_age_seconds is not None else _int_config(configuration, "cf_max_dump_age_seconds", 7200)
        if max_seeds < 1 or minimum < 0 or minimum > max_seeds or max_age < 0:
            raise ValueError("Invalid seed limits: require max >= 1, 0 <= minimum <= max, and age >= 0")

        root = config.repo_root()
        dump = Path(configuration.get("cf_seed_dump", "dnsseed.dump"))
        if not dump.is_absolute():
            dump = (args.config.resolve().parent if args.config else root) / dump
        dump = parser._safe_seed_dump_path(dump, root, args.allow_external_seed_dump)
        try:
            modified = dump.stat().st_mtime
        except FileNotFoundError:
            if args.dry_run:
                print("Dry run: seed dump not found; no Cloudflare request will be made: {}".format(dump))
                return 0
            raise
        if max_age and time.time() - modified > max_age:
            raise ValueError("Seed dump is stale; existing DNS records retained")

        hostname = cf.validate_hostname(configuration.get("cf_domain", ""), configuration.get("cf_domain_prefix", ""))
        port = str(int(configuration["wallet_port"]))
        min_protocol = _int_config(configuration, "min_peer_proto_version", 0)
        seed_candidates = parser.read_seed_dump(dump, port, root, args.allow_external_seed_dump,
                                                required_services=1, min_protocol=min_protocol)[:max_seeds]
        flagged_candidates = parser.read_seed_dump(dump, port, root, args.allow_external_seed_dump,
                                                   required_services=9, min_protocol=min_protocol,
                                                   allow_empty=True)[:max_seeds]

        if args.dry_run:
            for name, candidates in ((hostname, seed_candidates), ("x9." + hostname, flagged_candidates)):
                print("Dry run: {}: {} candidates (limit {}, deletion minimum {}).".format(name, len(candidates), max_seeds, minimum))
                for seed in candidates:
                    print("would ensure DNS-only {} {} {}".format("AAAA" if cf.isipv6(seed) else "A", name, seed))
                print("would delete stale/duplicate A/AAAA only after replacements are confirmed" if len(candidates) >= minimum
                      else "would retain existing records: below deletion minimum")
            print("Offline plan: current DNS records were not queried; exact adds/deletes are unknown.")
            return 0

        cloudflare = cf.CloudflareSeeder.from_configuration(configuration)
        # Check both hostnames before modifying either; a deficient candidate list fails closed.
        for flags, candidates in ((False, seed_candidates), (True, flagged_candidates)):
            current = cloudflare.get_seed_records(flags=flags)
            if len(candidates) < minimum and any(str(ipaddress.ip_address(record["content"])) not in candidates for record in current):
                raise ValueError("Refusing DNS replacement below the minimum viable seed count")
        for flags, candidates in ((False, seed_candidates), (True, flagged_candidates)):
            added, deleted = cloudflare.replace_seeds(candidates, minimum, flags=flags)
            logger.info("Updated %s%s: %s added, %s deleted", "x9." if flags else "", hostname, added, deleted)
        return 0
    except (ValueError, OSError, KeyError, errors.SeedsNotFound, errors.ZoneNotFound, errors.TooManyZones) as exc:
        logger.error("Update failed: %s", exc)
        return 1
    except Exception as exc:
        # SDK exceptions may include request details. Do not expose their messages or credentials.
        logger.error("Cloudflare update failed (%s); inspect zone permissions/connectivity and retry", type(exc).__name__)
        return 1


if __name__ == "__main__":
    sys.exit(main())
