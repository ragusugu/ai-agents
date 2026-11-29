"""Project-local account selection; public config never contains credentials."""

from dataclasses import dataclass
import os
from pathlib import Path

import boto3

ROOT = Path(__file__).resolve().parents[1]


class ConfigurationError(ValueError):
    pass


def project_values():
    values = {}
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip() and not line.lstrip().startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip("\"'")
    return values


@dataclass(frozen=True)
class AccountConfig:
    name: str
    region: str
    profile: str | None
    model: str | None


def selected_account(name=None, *, purpose="task"):
    values = project_values()
    def value(key, default=None):
        return os.environ.get(key, values.get(key, default))
    if purpose not in {"chat", "task"}:
        raise ConfigurationError("Provider purpose must be chat or task.")
    if name is None:
        selector = value("DESK_AWS_ACCOUNT", "auto")
        name = value("DESK_CHAT_ACCOUNT" if purpose == "chat" else "DESK_TASK_ACCOUNT", "original") if selector == "auto" else selector
    if name == "original":
        return AccountConfig(name, value("AWS_REGION", "us-east-1"), None, value("DESK_MODEL"))
    if name == "sugan":
        profile = value("DESK_SUGAN_AWS_PROFILE")
        if not profile:
            raise ConfigurationError("Set DESK_SUGAN_AWS_PROFILE to the existing verified personal-account profile.")
        return AccountConfig(name, value("DESK_SUGAN_AWS_REGION", "us-east-1"), profile, value("DESK_SUGAN_MODEL"))
    raise ConfigurationError("Account selection must be auto (purpose routing), original or sugan.")


def get_model(override=None, *, purpose="task", account=None):
    return override or selected_account(account, purpose=purpose).model


def make_aws_session(account=None, *, purpose="task"):
    config = account if isinstance(account, AccountConfig) else selected_account(account, purpose=purpose)
    if config.profile:
        # Explicit profile bypasses original static credentials in the environment.
        return boto3.Session(profile_name=config.profile, region_name=config.region)
    values = project_values()
    key = values.get("AWS_ACCESS_KEY_ID") or os.environ.get("AWS_ACCESS_KEY_ID")
    secret = values.get("AWS_SECRET_ACCESS_KEY") or os.environ.get("AWS_SECRET_ACCESS_KEY")
    token = values.get("AWS_SESSION_TOKEN") or os.environ.get("AWS_SESSION_TOKEN")
    if bool(key) != bool(secret):
        raise ConfigurationError("Original account credential configuration is incomplete; no alternate account was selected.")
    if key and secret:
        # Keep original project credentials authoritative; do not accidentally
        # select the global default profile (which belongs to the personal account).
        return boto3.Session(aws_access_key_id=key, aws_secret_access_key=secret,
                             aws_session_token=token or None, region_name=config.region)
    return boto3.Session(region_name=config.region)
