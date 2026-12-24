#!/usr/bin/env python3
"""Configure a local coding agent to talk to the Rechid server.

This is a setup helper only. The server itself is the native llama.cpp binary.
The script preserves existing user entries and refuses to overwrite conflicting
URLs/keys unless --force is passed.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

DEFAULT_URL = "http://127.0.0.1:8087/v1"
DEFAULT_MODEL = "qwen4-35b-a3b"
DEFAULT_PROVIDER = "rechid"
DEFAULT_KEY = "local-rechid"
DEFAULT_CTX = 16384
DEFAULT_MAX_TOKENS = 8192
BEGIN_MARK = "# >>> rechid-setup ({provider}) >>>"
END_MARK = "# <<< rechid-setup ({provider}) <<<"


def eprint(*args: Any) -> None:
    print(*args, file=sys.stderr)


def ensure_v1(url: str) -> str:
    url = url.rstrip("/")
    if url.endswith("/v1"):
        return url
    return url + "/v1"


def strip_v1(url: str) -> str:
    url = url.rstrip("/")
    if url.endswith("/v1"):
        url = url[: -3]
    return url


def default_paths(agent: str) -> Path:
    home = Path.home()
    if agent == "claude-code":
        return home / ".claude" / "settings.json"
    if agent == "opencode":
        return home / ".config" / "opencode" / "opencode.json"
    if agent == "pi":
        return home / ".pi" / "agent" / "models.json"
    if agent == "omp":
        return home / ".omp" / "agent" / "models.yml"
    if agent == "codex":
        return home / ".codex" / "config.toml"
    raise ValueError(f"unknown agent: {agent}")


def atomic_write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".rechid-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(value, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        os.replace(tmp, path)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".rechid-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, path)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def read_json(path: Path) -> tuple[dict, bool]:
    if not path.exists():
        return {}, False
    raw = path.read_text(encoding="utf-8")
    if not raw.strip():
        return {}, True
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError(f"{path} does not contain a JSON object")
    return value, True


def pi_provider(provider: str, url: str, model: str, ctx: int, key: str) -> dict:
    return {
        "baseUrl": url,
        "api": "openai-completions",
        "apiKey": key,
        "models": [
            {
                "id": model,
                "name": f"Rechid ({model})",
                "api": "openai-completions",
                "reasoning": True,
                "input": ["text"],
                "contextWindow": ctx,
                "maxTokens": DEFAULT_MAX_TOKENS,
                "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0},
                "compat": {
                    "supportsStore": False,
                    "supportsDeveloperRole": True,
                    "supportsMidConvoSystemMessages": True,
                    "supportsReasoningEffort": True,
                    "maxTokensField": "max_tokens",
                    "thinkingFormat": "openai",
                },
            }
        ],
    }


def opencode_provider(provider: str, url: str, model: str, ctx: int, key: str) -> dict:
    return {
        "npm": "@ai-sdk/openai-compatible",
        "name": f"Rechid (local) ({provider})",
        "options": {"baseURL": url, "apiKey": key},
        "models": {
            model: {
                "name": f"Rechid ({model})",
                "limit": {"context": ctx, "output": DEFAULT_MAX_TOKENS},
            }
        },
    }


def get_ci(value: Any, *keys: str) -> Any:
    cur = value
    for key in keys:
        if not isinstance(cur, dict) or key not in cur:
            return None
        cur = cur[key]
    return cur


def set_ci(root: dict, keys: list[str], value: Any) -> None:
    cur = root
    for key in keys[:-1]:
        nxt = cur.get(key)
        if not isinstance(nxt, dict):
            nxt = {}
            cur[key] = nxt
        cur = nxt
    cur[keys[-1]] = value


def configure_claude_code(
    path: Path, root: dict, existed: bool, url: str, model: str, key: str, apply: bool, force: bool
) -> tuple[bool, str]:
    anth_url = strip_v1(url)
    env = root.get("env")
    if not isinstance(env, dict):
        env = {}
        root["env"] = env
    conflicts = []
    if env.get("ANTHROPIC_BASE_URL") not in (None, anth_url):
        conflicts.append(f"ANTHROPIC_BASE_URL={env.get('ANTHROPIC_BASE_URL')!r}")
    if env.get("ANTHROPIC_MODEL") not in (None, model):
        conflicts.append(f"ANTHROPIC_MODEL={env.get('ANTHROPIC_MODEL')!r}")
    if env.get("ANTHROPIC_AUTH_TOKEN") not in (None, key):
        conflicts.append("ANTHROPIC_AUTH_TOKEN is already set")
    if conflicts and not force:
        return False, "refusing to overwrite Claude Code settings: " + ", ".join(conflicts) + " (use --force)"
    env["ANTHROPIC_BASE_URL"] = anth_url
    env["ANTHROPIC_AUTH_TOKEN"] = key
    env["ANTHROPIC_MODEL"] = model
    preview = {"env": {"ANTHROPIC_BASE_URL": anth_url, "ANTHROPIC_AUTH_TOKEN": "<REDACTED>", "ANTHROPIC_MODEL": model}}
    if not apply:
        return False, json.dumps(preview, ensure_ascii=False, indent=2)
    atomic_write_json(path, root)
    return True, f"Configured claude-code in {path}"


def configure_opencode(
    path: Path, root: dict, existed: bool, url: str, model: str, provider: str, key: str, ctx: int,
    apply: bool, force: bool,
) -> tuple[bool, str]:
    providers = root.get("provider")
    if not isinstance(providers, dict):
        providers = {}
        root["provider"] = providers
    existing = providers.get(provider)
    if isinstance(existing, dict):
        opts = existing.get("options")
        opts = opts if isinstance(opts, dict) else {}
        if opts.get("baseURL") not in (None, url) or opts.get("apiKey") not in (None, key):
            if not force:
                return False, "refusing to overwrite the existing OpenCode provider " + repr(provider) + " (use --force)"
    providers[provider] = opencode_provider(provider, url, model, ctx, key)
    if not apply:
        return False, json.dumps({provider: opencode_provider(provider, url, model, ctx, key)}, ensure_ascii=False, indent=2)
    atomic_write_json(path, root)
    return True, f"Configured opencode in {path}"


def configure_pi(
    path: Path, root: dict, existed: bool, url: str, model: str, provider: str, key: str, ctx: int,
    apply: bool, force: bool,
) -> tuple[bool, str]:
    providers = root.get("providers")
    if not isinstance(providers, dict):
        providers = {}
        root["providers"] = providers
    existing = providers.get(provider)
    if isinstance(existing, dict):
        if existing.get("baseUrl") not in (None, url) or existing.get("apiKey") not in (None, key):
            if not force:
                return False, "refusing to overwrite the existing Pi provider " + repr(provider) + " (use --force)"
    providers[provider] = pi_provider(provider, url, model, ctx, key)
    if not apply:
        return False, json.dumps({provider: pi_provider(provider, url, model, ctx, key)}, ensure_ascii=False, indent=2)
    atomic_write_json(path, root)
    return True, f"Configured pi in {path}"


def codex_block(provider: str, url: str, model: str, key: str, wire_api: str) -> str:
    return (
        f"{BEGIN_MARK.format(provider=provider)}\n"
        f"[model_providers.{provider}]\n"
        f'name = "Rechid (local)"\n'
        f'base_url = "{url}"\n'
        f'wire_api = "{wire_api}"\n'
        f'api_key = "{key}"\n'
        f"\n"
        f"# Example: codex -c model_provider={provider} -m {model}\n"
        f"{END_MARK.format(provider=provider)}\n"
    )


def configure_codex(
    path: Path, text: str, existed: bool, url: str, model: str, provider: str, key: str,
    wire_api: str, apply: bool,
) -> tuple[bool, str]:
    block = codex_block(provider, url, model, key, wire_api)
    begin = BEGIN_MARK.format(provider=provider)
    end = END_MARK.format(provider=provider)
    if not apply:
        return False, block

    if begin in text and end in text:
        start = text.index(begin)
        stop = text.index(end, start) + len(end)
        # Keep a trailing newline if the replacement block does not end with one.
        new_text = text[:start] + block + text[stop:]
        if not new_text.endswith("\n"):
            new_text += "\n"
    else:
        prefix = text
        if prefix and not prefix.endswith("\n"):
            prefix += "\n"
        if prefix and not prefix.endswith("\n\n"):
            prefix += "\n"
        new_text = prefix + block

    atomic_write_text(path, new_text)
    return True, f"Configured codex in {path}"


def yaml_block(provider: str, url: str, model: str, ctx: int, key: str) -> str:
    return (
        f"{BEGIN_MARK.format(provider=provider)}\n"
        f"  {provider}:\n"
        f'    baseUrl: "{url}"\n'
        f"    api: openai-completions\n"
        f'    apiKey: "{key}"\n'
        f"    models:\n"
        f"      - id: {model}\n"
        f'        name: "Rechid ({model})"\n'
        f"        contextWindow: {ctx}\n"
        f"        maxTokens: {DEFAULT_MAX_TOKENS}\n"
        f"{END_MARK.format(provider=provider)}\n"
    )


def configure_omp(
    path: Path, text: str, existed: bool, url: str, model: str, provider: str, key: str, ctx: int,
    apply: bool,
) -> tuple[bool, str]:
    block = yaml_block(provider, url, model, ctx, key)
    begin = BEGIN_MARK.format(provider=provider)
    end = END_MARK.format(provider=provider)
    if not apply:
        return False, block

    if begin in text and end in text:
        start = text.index(begin)
        stop = text.index(end, start) + len(end)
        new_text = text[:start] + block + text[stop:]
        if not new_text.endswith("\n"):
            new_text += "\n"
    else:
        # Find a top-level "providers:" mapping. If it is missing, append it.
        lines = text.splitlines(keepends=True)
        providers_idx: int | None = None
        for idx, line in enumerate(lines):
            if re.match(r"^providers:\s*(#.*)?$", line):
                providers_idx = idx
                break
        if providers_idx is None:
            prefix = text
            if prefix and not prefix.endswith("\n"):
                prefix += "\n"
            if prefix and not prefix.endswith("\n\n"):
                prefix += "\n"
            new_text = prefix + "providers:\n" + block
        else:
            # Insert after the providers: line, with two-space indentation for the first key.
            insertion = lines[: providers_idx + 1] + [block]
            new_text = "".join(insertion) + "".join(lines[providers_idx + 1 :])
        if not new_text.endswith("\n"):
            new_text += "\n"

    atomic_write_text(path, new_text)
    return True, f"Configured omp in {path}"


def check_claude_code(path: Path, url: str, model: str, key: str, key_explicit: bool) -> bool:
    if not path.exists():
        return False
    try:
        root, _ = read_json(path)
    except Exception:
        return False
    env = root.get("env")
    if not isinstance(env, dict):
        return False
    return (
        env.get("ANTHROPIC_BASE_URL") == strip_v1(url)
        and env.get("ANTHROPIC_MODEL") == model
        and (key_explicit or bool(env.get("ANTHROPIC_AUTH_TOKEN")))
    )


def check_opencode(path: Path, url: str, model: str, provider: str) -> bool:
    if not path.exists():
        return False
    try:
        root, _ = read_json(path)
    except Exception:
        return False
    p = get_ci(root, "provider", provider)
    if not isinstance(p, dict):
        return False
    opts = p.get("options")
    models = p.get("models")
    return (
        p.get("npm") == "@ai-sdk/openai-compatible"
        and isinstance(opts, dict)
        and opts.get("baseURL") == url
        and isinstance(models, dict)
        and model in models
    )


def check_pi(path: Path, url: str, model: str, provider: str) -> bool:
    if not path.exists():
        return False
    try:
        root, _ = read_json(path)
    except Exception:
        return False
    p = get_ci(root, "providers", provider)
    if not isinstance(p, dict):
        return False
    models = p.get("models")
    if not isinstance(models, list):
        return False
    return any(isinstance(m, dict) and m.get("id") == model for m in models)


def check_codex(path: Path, provider: str) -> bool:
    if not path.exists():
        return False
    text = path.read_text(encoding="utf-8", errors="replace")
    begin = BEGIN_MARK.format(provider=provider)
    end = END_MARK.format(provider=provider)
    if begin not in text or end not in text:
        return False
    start = text.index(begin)
    stop = text.index(end, start) + len(end)
    block = text[start:stop]
    return "[model_providers." + provider + "]" in block


def check_omp(path: Path, provider: str) -> bool:
    if not path.exists():
        return False
    text = path.read_text(encoding="utf-8", errors="replace")
    begin = BEGIN_MARK.format(provider=provider)
    end = END_MARK.format(provider=provider)
    if begin not in text or end not in text:
        return False
    start = text.index(begin)
    stop = text.index(end, start) + len(end)
    block = text[start:stop]
    return provider in block and "openai-completions" in block


AGENTS = {
    "pi": "Pi coding agent (~/.pi/agent/models.json)",
    "omp": "Oh My Pi (~/.omp/agent/models.yml)",
    "claude-code": "Claude Code (~/.claude/settings.json)",
    "codex": "Codex CLI (~/.codex/config.toml)",
    "opencode": "OpenCode (~/.config/opencode/opencode.json)",
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rechid setup", description="Configure an agent for Rechid.")
    parser.add_argument("agent", nargs="?", choices=sorted(AGENTS), help="agent to configure")
    parser.add_argument("--list", action="store_true", help="list supported agents")
    parser.add_argument("--apply", action="store_true", help="write the configuration (default is a dry run)")
    parser.add_argument("--check", action="store_true", help="verify the configuration")
    parser.add_argument("--uninstall", action="store_true", help="remove only the Rechid entry")
    parser.add_argument("--force", action="store_true", help="overwrite conflicting entries")
    parser.add_argument("--url", default=DEFAULT_URL, help=f"server base URL (default: {DEFAULT_URL})")
    parser.add_argument("--model", default=DEFAULT_MODEL, help=f"model ID (default: {DEFAULT_MODEL})")
    parser.add_argument("--provider", default=DEFAULT_PROVIDER, help=f"provider key (default: {DEFAULT_PROVIDER})")
    parser.add_argument("--api-key", default=DEFAULT_KEY, help=f"API key (default: {DEFAULT_KEY})")
    parser.add_argument("--ctx", type=int, default=DEFAULT_CTX, help=f"advertised context window (default: {DEFAULT_CTX})")
    parser.add_argument("--config-path", default=None, help="override the config file path")
    parser.add_argument(
        "--wire-api",
        default="responses",
        choices=["chat/completions", "responses"],
        help="Codex wire API (default: responses)",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    if args.list:
        print("Supported agents:")
        for agent, desc in AGENTS.items():
            print(f"  {agent:<12} {desc}")
        return 0

    if not args.agent:
        parser.error("an agent is required (or use --list)")

    agent = args.agent
    path = Path(args.config_path).expanduser() if args.config_path else default_paths(agent)
    url = ensure_v1(args.url)
    anth_url = strip_v1(url)

    if args.check:
        ok = False
        if agent == "claude-code":
            ok = check_claude_code(path, anth_url, args.model, args.api_key, args.api_key != DEFAULT_KEY)
        elif agent == "opencode":
            ok = check_opencode(path, url, args.model, args.provider)
        elif agent == "pi":
            ok = check_pi(path, url, args.model, args.provider)
        elif agent == "codex":
            ok = check_codex(path, args.provider)
        elif agent == "omp":
            ok = check_omp(path, args.provider)
        if ok:
            print(f"OK: {agent} is configured in {path}")
            return 0
        print(f"NOT CONFIGURED: {agent} in {path}")
        return 1

    if args.uninstall:
        if not path.exists():
            print(f"Nothing to remove: {path} does not exist.")
            return 0
        if agent in ("claude-code", "opencode", "pi"):
            try:
                root, _ = read_json(path)
            except Exception as exc:
                eprint(f"error: {exc}")
                return 1
            if agent == "claude-code":
                env = root.get("env")
                if isinstance(env, dict) and env.get("ANTHROPIC_BASE_URL") == anth_url:
                    env.pop("ANTHROPIC_BASE_URL", None)
                    env.pop("ANTHROPIC_MODEL", None)
                    if env.get("ANTHROPIC_AUTH_TOKEN") == args.api_key:
                        env.pop("ANTHROPIC_AUTH_TOKEN", None)
                    atomic_write_json(path, root)
                    print(f"Removed Rechid settings from {path}")
                    return 0
            elif agent == "opencode":
                providers = root.get("provider")
                if isinstance(providers, dict) and args.provider in providers:
                    providers.pop(args.provider)
                    atomic_write_json(path, root)
                    print(f"Removed Rechid provider from {path}")
                    return 0
            else:
                providers = root.get("providers")
                if isinstance(providers, dict) and args.provider in providers:
                    providers.pop(args.provider)
                    atomic_write_json(path, root)
                    print(f"Removed Rechid provider from {path}")
                    return 0
            print(f"No Rechid entry found in {path}")
            return 0
        else:
            text = path.read_text(encoding="utf-8", errors="replace")
            begin = BEGIN_MARK.format(provider=args.provider)
            end = END_MARK.format(provider=args.provider)
            if begin in text and end in text:
                start = text.index(begin)
                stop = text.index(end, start) + len(end)
                new_text = text[:start] + text[stop:]
                if not new_text.endswith("\n"):
                    new_text += "\n"
                atomic_write_text(path, new_text)
                print(f"Removed Rechid entry from {path}")
                return 0
            print(f"No Rechid entry found in {path}")
            return 0

    # Dry run by default.
    apply = args.apply

    try:
        if agent in ("claude-code", "opencode", "pi"):
            root, existed = read_json(path)
        else:
            root, existed = {}, path.exists()
    except Exception as exc:
        eprint(f"error: cannot read {path}: {exc}")
        return 1

    if agent == "claude-code":
        configured, message = configure_claude_code(
            path, root, existed, anth_url, args.model, args.api_key, apply, args.force
        )
    elif agent == "opencode":
        configured, message = configure_opencode(
            path, root, existed, url, args.model, args.provider, args.api_key, args.ctx, apply, args.force
        )
    elif agent == "pi":
        configured, message = configure_pi(
            path, root, existed, url, args.model, args.provider, args.api_key, args.ctx, apply, args.force
        )
    elif agent == "codex":
        text = path.read_text(encoding="utf-8", errors="replace") if existed else ""
        configured, message = configure_codex(
            path, text, existed, url, args.model, args.provider, args.api_key, args.wire_api, apply
        )
    else:
        text = path.read_text(encoding="utf-8", errors="replace") if existed else ""
        configured, message = configure_omp(
            path, text, existed, url, args.model, args.provider, args.api_key, args.ctx, apply
        )

    if apply and configured:
        print(message)
        print(f"Model: {args.model}  URL: {url}")
        return 0
    if not apply:
        print(message)
        print("\nThis was a dry run. Re-run with --apply to write the configuration.")
        return 0
    print(f"error: {message}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())