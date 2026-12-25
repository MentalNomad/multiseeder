"""Cloudflare interface."""

import ipaddress
import logging
import re

import errors

logger = logging.getLogger(__name__)


def validate_hostname(domain, prefix):
    def valid_name(value):
        return (isinstance(value, str) and 0 < len(value) <= 253
                and all(re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?", label)
                        for label in value.split(".")))

    if not valid_name(domain) or not valid_name(prefix):
        raise ValueError("cf_domain and cf_domain_prefix must be valid nonempty DNS names")
    hostname = prefix + "." + domain
    if len("x9." + hostname) > 253:
        raise ValueError("configured seed hostname is too long")
    return hostname.lower()


def isipv6(ip):
    return ipaddress.ip_address(ip).version == 6


def _lookup_zone_id(cloudflare, domain):
    logger.info("Resolving Cloudflare zone id for domain name: %s", domain)
    zones = cloudflare.zones.get(params={"name": domain})

    if not len(zones):
        raise errors.ZoneNotFound("Could not find zone named: {}".format(domain))

    if len(zones) > 1:
        raise errors.TooManyZones("More than one zone found named: {}".format(domain))

    return zones[0]["id"]


class CloudflareSeeder(object):
    """Cloudflare abstraction layer allowing DNS entries to be managed."""

    @staticmethod
    def from_configuration(configuration):
        # Offline planning and --help only need the standard library.
        import CloudFlare

        logger.debug("Creating CloudflareSeeder interface from configuration.")

        token = configuration.get("cf_api_token", "")
        user = configuration.get("cf_username", "")
        key = configuration.get("cf_api_key", "")
        domain = configuration.get("cf_domain", "")
        name = configuration.get("cf_domain_prefix", "")
        validate_hostname(domain, name)

        # The pinned SDK normalizes explicit empty credentials to None and skips
        # profile overrides for an empty profile. Do not inherit ambient auth.
        options = {"base_url": "https://api.cloudflare.com/client/v4",
                   "global_request_timeout": 20, "profile": "", "certtoken": "", "http_headers": []}
        if token:
            cloudflare = CloudFlare.CloudFlare(email="", key="", token=token, **options)
        elif user and key:
            cloudflare = CloudFlare.CloudFlare(email=user, key=key, token="", **options)
        else:
            raise ValueError("Cloudflare credentials are missing; set CLOUDFLARE_API_TOKEN, cf_api_token, or legacy cf_username/cf_api_key.")

        return CloudflareSeeder(cloudflare, domain, name)

    def __init__(self, cloudflare, domain, name):
        self.hostname = validate_hostname(domain, name)
        logger.debug("CloudflareSeeder creation for domain: %s name: %s", domain, name)
        self.cf = cloudflare
        self.domain = domain
        self.name = name
        self._zone_id = None

    @property
    def zone_id(self):
        if self._zone_id is None:
            self._zone_id = _lookup_zone_id(self.cf, self.domain)

        return self._zone_id

    def get_seed_records(self, flags=False):
        page = 0
        records = []
        zone_id = self.zone_id

        name_parts = [self.name, self.domain]

        if flags:
            name_parts.insert(0, "x9")

        # Query the exact name and filter locally; Cloudflare accepts only one type filter.
        hostname = ".".join(name_parts).lower()
        default_params = {"name": hostname, "per_page": 100}

        self.cf._base.raw = True
        try:
            while True:
                page += 1
                default_params["page"] = page

                logger.info("Getting page %s of DNS entries", page)
                raw_results = self.cf.zones.dns_records.get(zone_id, params=default_params)
                records.extend(record for record in raw_results["result"]
                               if record.get("type") in ("A", "AAAA")
                               and record.get("name", "").lower() == hostname)

                num_pages = raw_results["result_info"]["total_pages"]
                if page >= num_pages:
                    break
        finally:
            self.cf._base.raw = False

        return records

    def get_seeds(self):
        logger.debug("Getting seeds from Cloudflare")
        return list(dict.fromkeys(record["content"] for record in self.get_seed_records()))

    def _set_seed(self, seed, ttl=None, flags=False):
        new_record = {
            "name": self.hostname if not flags else "x9." + self.hostname,
            "type": "AAAA" if isipv6(seed) else "A",
            "content": seed,
            "proxied": False,
        }

        if ttl is not None:
            new_record["ttl"] = ttl

        logger.info("Adding %s record for %s", new_record["type"], new_record["name"])
        self.cf.zones.dns_records.post(self.zone_id, data=new_record)

    def replace_seeds(self, candidates, min_replacement_seeds, flags=False):
        """Add and verify DNS-only replacements before deleting stale or duplicate records."""
        desired = list(dict.fromkeys(str(ipaddress.ip_address(ip)) for ip in candidates))
        desired_set = set(desired)
        records = self.get_seed_records(flags=flags)

        def content(record):
            return str(ipaddress.ip_address(record["content"]))

        stale = [record for record in records if content(record) not in desired_set]
        if stale and len(desired) < min_replacement_seeds:
            raise ValueError("Refusing DNS replacement below the minimum viable seed count")

        present = {content(record) for record in records}
        for ip in desired:
            if ip not in present:
                self._set_seed(ip, flags=flags)
        for record in records:
            if content(record) in desired_set and record.get("proxied", False):
                self.cf.zones.dns_records.patch(self.zone_id, record["id"], data={"proxied": False})

        confirmed = self.get_seed_records(flags=flags)
        dns_only = {content(record) for record in confirmed if not record.get("proxied", False)}
        if not desired_set.issubset(dns_only):
            raise ValueError("Replacement records were not confirmed; existing records retained")

        kept = set()
        deleted = 0
        for record in confirmed:
            ip = content(record)
            if ip in desired_set and ip not in kept and not record.get("proxied", False):
                kept.add(ip)
                continue
            if len(desired) < min_replacement_seeds:
                continue
            self.cf.zones.dns_records.delete(self.zone_id, record["id"])
            deleted += 1
        return len(desired_set - present), deleted

    def set_seed(self, seed, ttl=None):
        self._set_seed(seed, ttl=ttl)
        self._set_seed(seed, ttl=ttl, flags=True)

    def delete_seeds(self, seeds):
        seed_set = set(seeds)
        logger.info("Deleting %s stale seeds from Cloudflare.", len(seed_set))
        for seed_record in self.get_seed_records() + self.get_seed_records(flags=True):
            if seed_record["content"] in seed_set:
                logger.debug("Found seed to delete: %s", seed_record["content"])
                self.cf.zones.dns_records.delete(self.zone_id, seed_record["id"])

    def set_seeds(self, seeds, ttl=None):
        for seed in list(dict.fromkeys(seeds)):
            self.set_seed(seed, ttl)
