"""Sincronização Git e GitHub Secrets integrada (usada pela GUI e utilitários)."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import subprocess

from promo_bot.state import SeenOffersStore, merge_state_dicts


@dataclass(slots=True)
class SyncStatus:
    """Estado resumido do repositório Git e CLI gh."""

    is_git_repo: bool
    branch: str = ""
    has_remote: bool = False
    remote_url: str = ""
    gh_authenticated: bool = False
    config_dirty: bool = False
    message: str = ""


@dataclass(slots=True)
class SyncActionResult:
    """Resultado de uma operação de sincronização Git/GitHub."""

    ok: bool
    message: str


def _run_cmd(
    args: list[str],
    cwd: Path,
    timeout: int = 30,
    stdin_text: str | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        cwd=str(cwd),
        input=stdin_text,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def get_sync_status(repo_dir: str | Path) -> SyncStatus:
    """Inspeciona se o diretório tem Git, remote origin e gh autenticado."""
    root = Path(repo_dir)
    if not (root / ".git").exists():
        return SyncStatus(is_git_repo=False, message="Repositório Git ainda não inicializado.")

    try:
        branch_res = _run_cmd(["git", "rev-parse", "--abbrev-ref", "HEAD"], root, timeout=10)
        branch = branch_res.stdout.strip() if branch_res.returncode == 0 else "main"

        rem_res = _run_cmd(["git", "remote", "get-url", "origin"], root, timeout=10)
        has_remote = rem_res.returncode == 0 and bool(rem_res.stdout.strip())
        remote_url = rem_res.stdout.strip() if has_remote else ""

        dirty_res = _run_cmd(["git", "status", "--porcelain", "config/targets.yaml"], root, timeout=10)
        config_dirty = bool(dirty_res.stdout.strip())

        gh_ok = False
        try:
            gh_res = _run_cmd(["gh", "auth", "status"], root, timeout=10)
            gh_ok = gh_res.returncode == 0
        except FileNotFoundError:
            gh_ok = False

        return SyncStatus(
            is_git_repo=True,
            branch=branch,
            has_remote=has_remote,
            remote_url=remote_url,
            gh_authenticated=gh_ok,
            config_dirty=config_dirty,
            message="Pronto" if has_remote else "Sem remote 'origin' configurado",
        )
    except Exception as exc:
        return SyncStatus(is_git_repo=True, message=f"Erro ao verificar Git: {exc}")


def pull_and_merge_state(
    repo_dir: str | Path,
    state_rel_path: str = "data/seen_offers.json",
) -> SyncActionResult:
    """Puxa atualizações da nuvem fazendo merge seguro em JSON para data/seen_offers.json."""
    root = Path(repo_dir)
    status = get_sync_status(root)
    if not status.is_git_repo:
        return SyncActionResult(False, "Repositório Git ainda não inicializado.")
    if not status.has_remote:
        return SyncActionResult(False, "Remote 'origin' ainda não configurado no GitHub.")

    state_file = root / state_rel_path
    local_raw: str | None = state_file.read_text(encoding="utf-8") if state_file.exists() else None
    local_data: dict = {"version": 1, "items": {}}
    if local_raw:
        try:
            local_data = json.loads(local_raw) or {"version": 1, "items": {}}
        except json.JSONDecodeError:
            local_data = {"version": 1, "items": {}}

    def _restore_local() -> None:
        if local_raw is not None:
            state_file.parent.mkdir(parents=True, exist_ok=True)
            state_file.write_text(local_raw, encoding="utf-8")

    checked_out = False
    try:
        fetch_res = _run_cmd(["git", "fetch", "origin"], root, timeout=30)
        if fetch_res.returncode != 0:
            return SyncActionResult(False, f"Falha no git fetch: {fetch_res.stderr.strip() or fetch_res.stdout.strip()}")

        # Evita conflito em seen_offers.json restaurando temporariamente a cópia HEAD antes do pull --rebase
        _run_cmd(["git", "checkout", "--", state_rel_path], root, timeout=10)
        checked_out = True

        branch = status.branch or "main"
        pull_res = _run_cmd(["git", "pull", "--rebase", "--autostash", "origin", branch], root, timeout=45)
        if pull_res.returncode != 0:
            _run_cmd(["git", "rebase", "--abort"], root, timeout=10)
            _restore_local()
            return SyncActionResult(False, f"Falha no git pull: {pull_res.stderr.strip() or pull_res.stdout.strip()}")

        remote_data: dict = {"version": 1, "items": {}}
        if state_file.exists():
            try:
                remote_data = json.loads(state_file.read_text(encoding="utf-8") or "{}") or {"version": 1, "items": {}}
            except json.JSONDecodeError:
                remote_data = {"version": 1, "items": {}}

        merged = merge_state_dicts(local_data, remote_data)
        store = SeenOffersStore(state_file)
        store._items = dict(merged.get("items") or {})
        store.save()

        count = len(store._items)
        return SyncActionResult(True, f"Histórico sincronizado com sucesso ({count} itens no total).")
    except Exception as exc:
        if checked_out:
            _restore_local()
        return SyncActionResult(False, f"Erro ao sincronizar histórico: {exc}")


def publish_config(
    repo_dir: str | Path,
    config_rel_path: str = "config/targets.yaml",
    state_rel_path: str = "data/seen_offers.json",
    include_state: bool = False,
) -> SyncActionResult:
    """Sincroniza estado remoto, commita config/targets.yaml (se alterado) e faz git push."""
    root = Path(repo_dir)
    status = get_sync_status(root)
    if not status.is_git_repo:
        return SyncActionResult(False, "Repositório Git ainda não inicializado.")
    if not status.has_remote:
        return SyncActionResult(False, "Remote 'origin' ainda não configurado no GitHub.")

    pull_res = pull_and_merge_state(root, state_rel_path=state_rel_path)
    if not pull_res.ok:
        return pull_res

    try:
        files_to_stage = [config_rel_path]
        if include_state:
            files_to_stage.append(state_rel_path)

        add_res = _run_cmd(["git", "add", *files_to_stage], root, timeout=15)
        if add_res.returncode != 0:
            return SyncActionResult(False, f"Erro no git add: {add_res.stderr.strip()}")

        diff_res = _run_cmd(["git", "diff", "--cached", "--quiet"], root, timeout=10)
        if diff_res.returncode == 0:
            return SyncActionResult(True, "Nenhuma alteração pendente para publicar no GitHub.")

        commit_res = _run_cmd(
            ["git", "commit", "-m", "chore: update targets config via GUI"],
            root,
            timeout=20,
        )
        if commit_res.returncode != 0:
            return SyncActionResult(False, f"Erro no git commit: {commit_res.stderr.strip() or commit_res.stdout.strip()}")

        branch = status.branch or "main"
        push_res = _run_cmd(["git", "push", "origin", branch], root, timeout=45)
        if push_res.returncode != 0:
            return SyncActionResult(False, f"Erro no git push: {push_res.stderr.strip() or push_res.stdout.strip()}")

        return SyncActionResult(True, "Regras publicadas no GitHub com sucesso!")
    except Exception as exc:
        return SyncActionResult(False, f"Erro ao publicar no GitHub: {exc}")


def sync_telegram_secrets(repo_dir: str | Path, bot_token: str, chat_id: str) -> SyncActionResult:
    """Envia TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID ao cofre do GitHub Actions via stdin."""
    token = (bot_token or "").strip()
    cid = (chat_id or "").strip()
    if not token or not cid:
        return SyncActionResult(False, "Preencha TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID antes de enviar.")

    root = Path(repo_dir)
    try:
        for name, value in (("TELEGRAM_BOT_TOKEN", token), ("TELEGRAM_CHAT_ID", cid)):
            res = subprocess.run(
                ["gh", "secret", "set", name],
                cwd=str(root),
                input=value,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
            )
            if res.returncode != 0:
                err = (res.stderr or res.stdout or "").replace(token, "[REDACTED]").strip()
                return SyncActionResult(False, f"Falha ao gravar secret {name}: {err or 'erro desconhecido'}")
        return SyncActionResult(True, "Segredos do Telegram enviados ao GitHub Actions com segurança!")
    except FileNotFoundError:
        return SyncActionResult(False, "GitHub CLI (gh) não encontrado no PATH.")
    except Exception as exc:
        safe = str(exc).replace(token, "[REDACTED]")
        return SyncActionResult(False, f"Erro ao enviar secrets: {safe}")
