import contextlib
import io
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "cf-uploader"))
import cf
import config
import parser
import seeder


def row(ip, port=8338, good=1, services=9, protocol=70016):
    endpoint = "[{}]:{}".format(ip, port) if ":" in ip else "{}:{}".format(ip, port)
    return '{} {} 1700000000 100% 100% 100% 100% 100% 100 {:08x} {} "/BTG:0.17.1/"\n'.format(endpoint, good, services, protocol)


class FakeAPI:
    def __init__(self, records=(), fail_post=None, drop_posts=False):
        self.records = [dict(record) for record in records]
        self.events = []
        self.fail_post = fail_post
        self.drop_posts = drop_posts
        self._base = SimpleNamespace(raw=False)
        self.zones = SimpleNamespace(get=lambda params: [{"id": "zone"}], dns_records=self)
        self.next_id = 1000

    def get(self, zone, params):
        if params.get("type") == "A,AAAA":
            raise ValueError("invalid type filter")
        matches = [r.copy() for r in self.records if r["name"] == params["name"]]
        page, size = params["page"], params["per_page"]
        return {"result": matches[(page - 1) * size:page * size],
                "result_info": {"total_pages": (len(matches) + size - 1) // size}}

    def post(self, zone, data):
        self.events.append(("post", data["name"], data["content"]))
        if sum(event[0] == "post" for event in self.events) == self.fail_post:
            raise RuntimeError("synthetic API failure")
        if not self.drop_posts:
            self.next_id += 1
            self.records.append(dict(data, id=str(self.next_id)))

    def patch(self, zone, record_id, data):
        self.events.append(("patch", record_id))
        next(record for record in self.records if record["id"] == record_id).update(data)

    def delete(self, zone, record_id):
        self.events.append(("delete", record_id))
        self.records = [record for record in self.records if record["id"] != record_id]


def record(ip, name="mainnet.seed.example.org", record_id="old", proxied=False):
    return {"id": record_id, "name": name, "type": "AAAA" if ":" in ip else "A",
            "content": ip, "proxied": proxied}


class ReplacementTests(unittest.TestCase):
    candidates = ["8.8.8.8", "1.1.1.1", "9.9.9.9"]

    def client(self, api):
        return cf.CloudflareSeeder(api, "example.org", "mainnet.seed")

    def test_success_adds_before_deleting_and_is_idempotent(self):
        api = FakeAPI([record("4.2.2.2")])
        client = self.client(api)
        self.assertEqual(client.replace_seeds(self.candidates, 3), (3, 1))
        self.assertEqual([event[0] for event in api.events], ["post"] * 3 + ["delete"])
        self.assertTrue(all(r["proxied"] is False for r in api.records))
        self.assertEqual(client.replace_seeds(self.candidates, 3), (0, 0))

    def test_total_and_partial_add_failure_preserve_old_records(self):
        for failed_call in (1, 2, 3):
            with self.subTest(failed_call=failed_call):
                api = FakeAPI([record("4.2.2.2")], fail_post=failed_call)
                with self.assertRaises(RuntimeError):
                    self.client(api).replace_seeds(self.candidates, 3)
                self.assertIn("old", [r["id"] for r in api.records])
                self.assertFalse(any(event[0] == "delete" for event in api.events))

    def test_confirmation_failure_preserves_old_records(self):
        api = FakeAPI([record("4.2.2.2")], drop_posts=True)
        with self.assertRaisesRegex(ValueError, "not confirmed"):
            self.client(api).replace_seeds(self.candidates, 3)
        self.assertEqual(len(api.records), 1)

    def test_below_minimum_makes_no_changes(self):
        api = FakeAPI([record("4.2.2.2")])
        with self.assertRaisesRegex(ValueError, "minimum"):
            self.client(api).replace_seeds(self.candidates[:2], 3)
        self.assertEqual(api.events, [])

    def test_duplicate_cleanup_and_proxy_repair(self):
        api = FakeAPI([record("8.8.8.8", proxied=True), record("8.8.8.8", record_id="dup")])
        self.client(api).replace_seeds(self.candidates, 3)
        self.assertEqual(len(api.records), 3)
        self.assertTrue(all(not r["proxied"] for r in api.records))

    def test_ipv6_canonicalization(self):
        api = FakeAPI([record("2606:4700:4700:0:0:0:0:1111")])
        self.client(api).replace_seeds(["2606:4700:4700::1111"], 3)
        self.assertEqual(api.events, [])

    def test_flags_reconcile_independently(self):
        api = FakeAPI([record("4.2.2.2"), record("4.2.2.3", name="x9.mainnet.seed.example.org", record_id="flag")])
        self.client(api).replace_seeds(self.candidates, 3, flags=True)
        self.assertIn("old", [r["id"] for r in api.records])
        self.assertNotIn("flag", [r["id"] for r in api.records])

    def test_pagination_and_non_address_record_preservation(self):
        records = [record("8.8.8.8", record_id=str(i)) for i in range(201)]
        records.append(dict(record("hello", record_id="txt"), type="TXT"))
        api = FakeAPI(records)
        client = self.client(api)
        self.assertEqual(len(client.get_seed_records()), 201)
        self.assertFalse(api._base.raw)
        client.replace_seeds(self.candidates, 3)
        self.assertIn("txt", [r["id"] for r in api.records])


class ConfigurationAndCLITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.root_patch = patch.object(config, "repo_root", return_value=self.root)
        self.root_patch.start()
        self.addCleanup(self.root_patch.stop)

    def write_network(self, name="BTG", port=8338, prefix="mainnet.seed", rows=None):
        network_dir = self.root / name
        network_dir.mkdir(exist_ok=True)
        settings = network_dir / "settings.conf"
        settings.write_text('cf_domain="example.org"\ncf_domain_prefix="{}"\nwallet_port="{}"\ncf_seed_dump="dnsseed.dump"\nmin_peer_proto_version="70016"\n'.format(prefix, port), encoding="utf-8")
        dump = network_dir / "dnsseed.dump"
        dump.write_text(rows if rows is not None else "".join(row(ip, port) for ip in ReplacementTests.candidates), encoding="utf-8")
        return settings, dump

    def run_cli(self, args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = seeder.main(args)
        return result, output.getvalue()

    def test_three_networks_are_isolated_and_dry_run_never_contacts_api(self):
        with patch.object(cf.CloudflareSeeder, "from_configuration", side_effect=AssertionError("network forbidden")):
            for name, port, prefix in (("BTG", 8338, "mainnet.seed"), ("TBTG", 18338, "testnet.seed"), ("NBTG", 28338, "notenet.seed")):
                with self.subTest(network=name):
                    rows = row("8.8.8.8", port) + row("1.1.1.1", 1234)
                    settings, _ = self.write_network(name, port, prefix, rows)
                    with patch.dict(os.environ, {"CLOUDFLARE_API_TOKEN": "never-print-this"}):
                        result, output = self.run_cli(["--config", str(settings), "--dry-run"])
                    self.assertEqual(result, 0)
                    self.assertIn(prefix + ".example.org", output)
                    self.assertIn("8.8.8.8", output)
                    self.assertNotIn("1.1.1.1", output)
                    self.assertNotIn("never-print-this", output)

    def test_live_api_failure_returns_nonzero_and_does_not_log_secret(self):
        settings, _ = self.write_network()
        api = FakeAPI([record("4.2.2.2")], fail_post=1)
        with patch.object(cf.CloudflareSeeder, "from_configuration", return_value=cf.CloudflareSeeder(api, "example.org", "mainnet.seed")):
            with self.assertLogs(seeder.logger, level="ERROR") as logs:
                result, _ = self.run_cli(["--config", str(settings), "--quiet"])
        self.assertEqual(result, 1)
        self.assertIn("old", [r["id"] for r in api.records])
        self.assertNotIn("synthetic API failure", " ".join(logs.output))

    def test_three_live_instances_preserve_other_hostnames(self):
        api = FakeAPI([record("4.2.2.2", name="unrelated.example.org")])
        def factory(configuration):
            return cf.CloudflareSeeder(api, configuration["cf_domain"], configuration["cf_domain_prefix"])
        with patch.object(cf.CloudflareSeeder, "from_configuration", side_effect=factory):
            for name, port, prefix in (("BTG", 8338, "mainnet.seed"), ("TBTG", 18338, "testnet.seed"), ("NBTG", 28338, "notenet.seed")):
                settings, _ = self.write_network(name, port, prefix)
                self.assertEqual(self.run_cli(["--config", str(settings)])[0], 0)
                matches = [r for r in api.records if r["name"] == prefix + ".example.org"]
                self.assertEqual(len(matches), 3)
        self.assertEqual(len(api.records), 19)
        self.assertIn("old", [r["id"] for r in api.records])

    def test_deficient_flagged_pool_retains_both_hostnames(self):
        settings, _ = self.write_network(rows="".join(row(ip, services=1) for ip in ReplacementTests.candidates))
        api = FakeAPI([record("4.2.2.2"), record("4.2.2.3", name="x9.mainnet.seed.example.org", record_id="flag")])
        with patch.object(cf.CloudflareSeeder, "from_configuration", return_value=cf.CloudflareSeeder(api, "example.org", "mainnet.seed")):
            with self.assertLogs(seeder.logger, level="ERROR"):
                self.assertEqual(self.run_cli(["--config", str(settings)])[0], 1)
        self.assertEqual(api.events, [])

    def test_explicit_zero_minimum_is_honored(self):
        settings, _ = self.write_network()
        result, output = self.run_cli(["--config", str(settings), "--dry-run", "--min-replacement-seeds", "0"])
        self.assertEqual(result, 0)
        self.assertIn("deletion minimum 0", output)

    def test_invalid_limits_fail_before_api(self):
        settings, _ = self.write_network()
        for options in (("--max-seeds", "0"), ("--min-replacement-seeds", "-1"), ("--max-seeds", "2")):
            with self.subTest(options=options), self.assertLogs(seeder.logger, level="ERROR"):
                self.assertEqual(self.run_cli(["--config", str(settings), "--dry-run", *options])[0], 1)

    def test_stale_dump_is_rejected(self):
        settings, dump = self.write_network()
        os.utime(dump, (time.time() - 8000,) * 2)
        with self.assertLogs(seeder.logger, level="ERROR"):
            self.assertEqual(self.run_cli(["--config", str(settings), "--dry-run"])[0], 1)

    def test_external_path_requires_opt_in(self):
        _, dump = self.write_network()
        with self.assertRaisesRegex(ValueError, "inside"):
            parser._safe_seed_dump_path(dump, self.root / "other")
        self.assertEqual(parser._safe_seed_dump_path(dump, self.root / "other", True), dump.resolve())
        with self.assertRaisesRegex(ValueError, "control"):
            parser._safe_seed_dump_path("dump\nfile", self.root, True)

    def test_hard_seed_ipv6_and_endpoints(self):
        seeds = self.root / "hard-seeds"
        seeds.write_text("2606:4700:4700::1111\n[2606:4700:4700::1111]:8338\n8.8.8.8:8338\n", encoding="utf-8")
        self.assertEqual(parser.read_hard_seeds(seeds), ["2606:4700:4700::1111", "8.8.8.8"])

    def test_legacy_default_settings_and_semicolon_values(self):
        settings, _ = self.write_network()
        (self.root / "settings.conf").write_text(settings.read_text(), encoding="utf-8")
        (self.root / "dnsseed.dump").write_text(row("8.8.8.8"), encoding="utf-8")
        self.assertEqual(self.run_cli(["--dry-run"])[0], 0)
        self.assertEqual(config._clean_value('"example.org";'), "example.org")

    def test_environment_token_precedence(self):
        settings, _ = self.write_network()
        with settings.open("a", encoding="utf-8") as stream:
            stream.write('cf_api_token="config-token"\n')
        with patch.dict(os.environ, {"CLOUDFLARE_API_TOKEN": "env-token"}):
            self.assertEqual(config.read_local_config(settings)["cf_api_token"], "env-token")

    def test_token_and_legacy_sdk_constructors(self):
        base = {"cf_domain": "example.org", "cf_domain_prefix": "mainnet.seed", "cf_username": "a@example.org", "cf_api_key": "legacy"}
        with patch.object(cf.CloudFlare, "CloudFlare") as constructor:
            cf.CloudflareSeeder.from_configuration(dict(base, cf_api_token="token"))
            self.assertEqual(constructor.call_args.kwargs["token"], "token")
            self.assertEqual(constructor.call_args.kwargs["email"], "")
            self.assertEqual(constructor.call_args.kwargs["key"], "")
            cf.CloudflareSeeder.from_configuration(base)
            self.assertEqual(constructor.call_args.kwargs["key"], "legacy")

    def test_real_sdk_auth_isolated_from_ambient_credentials_and_profile(self):
        base = {"cf_domain": "example.org", "cf_domain_prefix": "mainnet.seed"}
        ambient = {"CLOUDFLARE_API_KEY": "ambient-key", "CLOUDFLARE_EMAIL": "ambient@example.org",
                   "CLOUDFLARE_API_TOKEN": "ambient-token", "CLOUDFLARE_HTTP_HEADERS": "Authorization: Bearer ambient-header"}
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, ".cloudflare.cfg").write_text("[CloudFlare]\nemail=profile@example.org\nkey=profile-key\ntoken.get=profile-token\n", encoding="utf-8")
            original = Path.cwd()
            try:
                os.chdir(directory)
                with patch.dict(os.environ, ambient):
                    client = cf.CloudflareSeeder.from_configuration(dict(base, cf_api_token="selected-token"))
                    client.cf._base._add_headers("GET", None, None)
                    client.cf._base._add_auth_headers("GET")
                    self.assertEqual(client.cf._base.headers["Authorization"], "Bearer selected-token")
                    self.assertNotIn("X-Auth-Key", client.cf._base.headers)
                    self.assertNotIn("X-Auth-Email", client.cf._base.headers)
                    legacy = cf.CloudflareSeeder.from_configuration(dict(base, cf_username="selected@example.org", cf_api_key="selected-key"))
                    legacy.cf._base._add_headers("POST", None, None)
                    legacy.cf._base._add_auth_headers("POST")
                    self.assertEqual(legacy.cf._base.headers["X-Auth-Key"], "selected-key")
                    self.assertEqual(legacy.cf._base.headers["X-Auth-Email"], "selected@example.org")
                    self.assertNotIn("Authorization", legacy.cf._base.headers)
            finally:
                os.chdir(original)

    def test_hostname_validation(self):
        for domain, prefix in (("", "seed"), ("example.org", ""), ("example.org\n", "seed"), ("example.org", "-seed"), ("example.org", "a" * 64)):
            with self.subTest(domain=domain, prefix=prefix), self.assertRaises(ValueError):
                cf.validate_hostname(domain, prefix)

    def test_parser_filters_protocol_services_ports_and_private_ips(self):
        rows = (row("8.8.8.8") + row("8.8.8.8") + row("1.1.1.1", services=1)
                + row("9.9.9.9", protocol=70015) + row("127.0.0.1")
                + row("10.0.0.1") + row("4.2.2.2", good=0)
                + row("4.2.2.3", port=18338) + "invalid:8338 1\n"
                + row("2606:4700:4700::1111"))
        _, dump = self.write_network(rows=rows)
        normal = parser.read_seed_dump(dump, "8338", self.root, required_services=1, min_protocol=70016)
        flagged = parser.read_seed_dump(dump, "8338", self.root, required_services=9, min_protocol=70016)
        self.assertEqual(normal, ["8.8.8.8", "1.1.1.1", "2606:4700:4700::1111"])
        self.assertEqual(flagged, ["8.8.8.8", "2606:4700:4700::1111"])

    def test_max_records_per_hostname(self):
        settings, _ = self.write_network(rows="".join(row("8.8.8.{}".format(i)) for i in range(1, 31)))
        result, output = self.run_cli(["--config", str(settings), "--dry-run"])
        self.assertEqual(result, 0)
        self.assertEqual(output.count("would ensure"), 50)


if __name__ == "__main__":
    unittest.main()
