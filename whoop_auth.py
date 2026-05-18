#!/usr/bin/env python3
"""Small helper for WHOOP OAuth 2.0 authorization."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parent
ENV_PATH = ROOT / ".env"

AUTHORIZE_URL = "https://api.prod.whoop.com/oauth/oauth2/auth"
TOKEN_URL = "https://api.prod.whoop.com/oauth/oauth2/token"
REDIRECT_URI = "https://owen7lloyd.github.io/fitness-privacy/callback.html"
SCOPES = " ".join(
    [
        "read:recovery",
        "read:cycles",
        "read:workout",
        "read:sleep",
        "read:profile",
        "read:body_measurement",
        "offline",
    ]
)


def load_env() -> dict[str, str]:
    values: dict[str, str] = {}
    if ENV_PATH.exists():
        for raw_line in ENV_PATH.read_text().splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    return values


def upsert_env(entries: dict[str, str]) -> None:
    existing_lines = ENV_PATH.read_text().splitlines() if ENV_PATH.exists() else []
    seen: set[str] = set()
    output: list[str] = []

    for raw_line in existing_lines:
        if "=" not in raw_line or raw_line.lstrip().startswith("#"):
            output.append(raw_line)
            continue
        key, _ = raw_line.split("=", 1)
        key = key.strip()
        if key in entries:
            output.append(f"{key}={entries[key]}")
            seen.add(key)
        else:
            output.append(raw_line)

    for key, value in entries.items():
        if key not in seen:
            output.append(f"{key}={value}")

    ENV_PATH.write_text("\n".join(output).rstrip() + "\n")


def require_env(env: dict[str, str], *keys: str) -> None:
    missing = [key for key in keys if not env.get(key)]
    if missing:
        raise SystemExit(f"Missing required .env values: {', '.join(missing)}")


def start() -> None:
    env = load_env()
    require_env(env, "WHOOP_CLIENT_ID")
    params = {
        "client_id": env["WHOOP_CLIENT_ID"],
        "redirect_uri": REDIRECT_URI,
        "response_type": "code",
        "scope": SCOPES,
        "state": "whoop123",
    }
    print(f"{AUTHORIZE_URL}?{urlencode(params)}")


def extract_code(value: str) -> str:
    if "://" not in value:
        return value
    parsed = urlparse(value)
    params = parse_qs(parsed.query)
    try:
        return params["code"][0]
    except KeyError as exc:
        raise SystemExit("No `code` parameter found in the callback URL.") from exc


def finish(code_or_url: str) -> None:
    env = load_env()
    require_env(env, "WHOOP_CLIENT_ID", "WHOOP_CLIENT_SECRET")
    data = urlencode(
        {
            "grant_type": "authorization_code",
            "client_id": env["WHOOP_CLIENT_ID"],
            "client_secret": env["WHOOP_CLIENT_SECRET"],
            "code": extract_code(code_or_url),
            "redirect_uri": REDIRECT_URI,
        }
    ).encode()
    request = Request(TOKEN_URL, data=data, method="POST")
    with urlopen(request) as response:
        payload = json.loads(response.read().decode())
    expires_at = int(time.time()) + int(payload["expires_in"])
    upsert_env(
        {
            "WHOOP_ACCESS_TOKEN": payload["access_token"],
            "WHOOP_REFRESH_TOKEN": payload.get("refresh_token", ""),
            "WHOOP_EXPIRES_AT": str(expires_at),
        }
    )
    refresh_note = " with refresh token" if payload.get("refresh_token") else ""
    print(f"WHOOP authorization complete{refresh_note}.")


def main() -> None:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("start")
    finish_parser = subparsers.add_parser("finish")
    finish_parser.add_argument("code_or_url")
    args = parser.parse_args()

    if args.command == "start":
        start()
    elif args.command == "finish":
        finish(args.code_or_url)


if __name__ == "__main__":
    main()
