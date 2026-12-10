"""Simple config reading."""

import configparser
import io
import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)


def repo_root():
    return Path(__file__).resolve().parents[1]


def _strip_libconfig_comments(line):
    in_quote = False
    escaped = False
    for index, char in enumerate(line):
        if char == '"' and not escaped:
            in_quote = not in_quote
        if not in_quote and line[index:index + 2] == "//":
            return line[:index].rstrip()
        escaped = char == "\\" and not escaped
        if char != "\\":
            escaped = False
    return line.rstrip()


def _preprocess_contents(contents):
    lines = ["[general]"]
    for line in contents.splitlines():
        stripped = _strip_libconfig_comments(line)
        if stripped.strip():
            lines.append(stripped)
    return "\n".join(lines) + "\n"


def get_conf_file_contents(conf_file=None):
    path = Path(conf_file) if conf_file else repo_root() / "settings.conf"
    if path.exists():
        logger.info("Found conf file %s", path)
        with open(path, "r", encoding="utf-8") as f:
            return _preprocess_contents(f.read())

    return None


def _clean_value(value):
    if value is None:
        return ""
    value = value.strip()
    if value.endswith(";"):
        value = value[:-1].rstrip()
    return value.strip('"')


def read_config_section(config, section):
    logger.info("Reading section %s from config.", section)

    configuration = {}
    options = config.options(section)

    for option in options:
        try:
            configuration[option] = _clean_value(config.get(section, option))
            if any(secret in option.lower() for secret in ("api_key", "api_token", "password", "secret")):
                logger.debug("Successfully read option %s: <redacted>", option)
            else:
                logger.debug("Successfully read option %s: %s", option, configuration[option])
        except configparser.NoOptionError:
            logger.warning("Could not read config option %s from section %s", option, section)
            configuration[option] = ""

    configuration["cf_api_token"] = os.environ.get("CLOUDFLARE_API_TOKEN", configuration.get("cf_api_token", ""))
    return configuration


def read_local_config(conf_file=None):
    contents = get_conf_file_contents(conf_file)
    if contents is None:
        raise FileNotFoundError("settings.conf not found")

    config_parser = configparser.RawConfigParser()
    config_parser.read_file(io.StringIO(contents))
    return read_config_section(config_parser, "general")
