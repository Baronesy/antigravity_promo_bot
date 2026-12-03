"""Leitura e gravação segura de credenciais locais em .env."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import dotenv_values, load_dotenv


def load_local_env(base_dir: str | Path) -> None:
    """Carrega variáveis do .env local (sem sobrescrever variáveis já exportadas no ambiente)."""
    env_path = Path(base_dir) / ".env"
    if env_path.exists():
        load_dotenv(env_path, override=False)


def read_telegram_env(base_dir: str | Path) -> tuple[str, str]:
    """Retorna (bot_token, chat_id) combinando ambiente atual e arquivo .env local."""
    env_path = Path(base_dir) / ".env"
    file_vals = dotenv_values(env_path) if env_path.exists() else {}
    token = (os.environ.get("TELEGRAM_BOT_TOKEN") or file_vals.get("TELEGRAM_BOT_TOKEN") or "").strip()
    chat_id = (os.environ.get("TELEGRAM_CHAT_ID") or file_vals.get("TELEGRAM_CHAT_ID") or "").strip()
    return token, chat_id


def save_telegram_env(base_dir: str | Path, bot_token: str, chat_id: str) -> Path:
    """Grava/atualiza TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID em .env preservando demais chaves."""
    env_path = Path(base_dir) / ".env"
    lines: list[str] = []
    if env_path.exists():
        lines = env_path.read_text(encoding="utf-8").splitlines()

    updates = {
        "TELEGRAM_BOT_TOKEN": (bot_token or "").strip(),
        "TELEGRAM_CHAT_ID": (chat_id or "").strip(),
    }
    written: set[str] = set()
    new_lines: list[str] = []

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in line:
            new_lines.append(line)
            continue
        key = line.split("=", 1)[0].strip()
        if key in updates:
            new_lines.append(f"{key}={updates[key]}")
            written.add(key)
        else:
            new_lines.append(line)

    for key, val in updates.items():
        if key not in written:
            new_lines.append(f"{key}={val}")

    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    os.environ["TELEGRAM_BOT_TOKEN"] = updates["TELEGRAM_BOT_TOKEN"]
    os.environ["TELEGRAM_CHAT_ID"] = updates["TELEGRAM_CHAT_ID"]
    return env_path
