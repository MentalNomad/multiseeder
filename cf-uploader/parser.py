import ipaddress
import logging
from pathlib import Path

import errors

logger = logging.getLogger(__name__)


def _parse_seed_endpoint(endpoint):
    endpoint = endpoint.strip()
    if endpoint.startswith("["):
        addr, sep, port = endpoint[1:].partition("]:")
        if sep != "]:":
            raise ValueError("invalid IPv6 endpoint")
    else:
        addr, sep, port = endpoint.rpartition(":")
        if sep != ":":
            raise ValueError("missing port")

    ip = ipaddress.ip_address(addr)
    port_num = int(port)
    if port_num < 1 or port_num > 65535:
        raise ValueError("invalid port")

    return str(ip), str(port_num)


def _safe_seed_dump_path(seeds_file, repo_root, allow_external=False):
    value = str(seeds_file)
    if len(value) > 4096 or any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise ValueError("seed dump path is too long or contains control characters")
    candidate = Path(seeds_file)
    if not candidate.is_absolute():
        candidate = Path(repo_root) / candidate

    resolved = candidate.resolve()
    root = Path(repo_root).resolve()

    if not allow_external and root not in (resolved, *resolved.parents):
        raise ValueError("seed dump path must stay inside the repository")

    return resolved


def read_hard_seeds(hard_seeds_file):
    logger.debug("Reading hard seeds file: %s", hard_seeds_file)

    hard_seeds = []
    with open(hard_seeds_file, encoding="utf-8") as seed_lines:
        for line in seed_lines:
            stripped_line = line.strip()
            if not stripped_line:
                continue

            try:
                ip = str(ipaddress.ip_address(stripped_line))
            except ValueError:
                ip, _ = _parse_seed_endpoint(stripped_line)
            hard_seeds.append(ip)

    if not hard_seeds:
        raise errors.SeedsNotFound("No seeds read from the hard seeds list: {}".format(hard_seeds_file))

    return list(dict.fromkeys(hard_seeds))


def read_seed_dump(seeds_file, valid_port, repo_root, allow_external=False,
                   required_services=0, min_protocol=0, allow_empty=False):
    seed_path = _safe_seed_dump_path(seeds_file, repo_root, allow_external)
    logger.debug("Reading seeds dump file: %s", seed_path)

    addresses = []
    with open(seed_path, encoding="utf-8") as seeds:
        for line in seeds:
            if line.startswith("#"):
                continue

            components = line.split()
            if len(components) < 2:
                continue

            try:
                ip_addr, port = _parse_seed_endpoint(components[0])
                ip = ipaddress.ip_address(ip_addr)
                # ipaddress can classify multicast groups as global. Seeds must be unicast.
                if not ip.is_global or ip.is_multicast or getattr(ip, "scope_id", None):
                    continue
                if required_services or min_protocol:
                    if len(components) < 11:
                        continue
                    services = int(components[9], 16)
                    protocol = int(components[10])
                    if services & required_services != required_services or protocol < min_protocol:
                        continue
            except ValueError:
                logger.debug("Could not parse IP from %s - skipping.", components[0])
                continue

            if port == str(valid_port) and components[1] == "1":
                addresses.append(ip_addr)

    deduped = list(dict.fromkeys(addresses))
    logger.info("Found %s good unique IP addresses from dump file.", len(deduped))

    if not deduped and not allow_empty:
        raise errors.SeedsNotFound("No good seeds read from seeds dump file: {}".format(seed_path))

    return deduped
