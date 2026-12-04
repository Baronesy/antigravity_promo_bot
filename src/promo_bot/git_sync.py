"""Git and GitHub Secrets synchronization helpers (used by GUI and CLI)."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import subprocess

from promo_bot.state import SeenOffersStore, merge_state_dicts

_WORKFLOW_REL_PATH = ".github/workflows/monitor.yml"


@dataclass(slots=True)
class SyncStatus:
    """Summary of local Git repository and GitHub CLI authentication status."""

    is_git_repo: bool
    branch: str = ""
    has_remote: bool = False
    remote_url: str = ""
    gh_authenticated: bool = False
    config_dirty: bool = False
    message: str = ""


@dataclass(slots=True)
class SyncActionResult:
    """Result of a Git or GitHub synchronization action."""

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
    """Inspects Git repository, remote origin, dirty files, and gh CLI auth status."""
    root = Path(repo_dir)
    if not (root / ".git").exists():
        return SyncStatus(is_git_repo=False, message="Git repository is not initialized yet.")

    try:
        branch_res = _run_cmd(["git", "rev-parse", "--abbrev-ref", "HEAD"], root, timeout=10)
        branch = branch_res.stdout.strip() if branch_res.returncode == 0 else "main"

        rem_res = _run_cmd(["git", "remote", "get-url", "origin"], root, timeout=10)
        has_remote = rem_res.returncode == 0 and bool(rem_res.stdout.strip())
        remote_url = rem_res.stdout.strip() if has_remote else ""

        dirty_res = _run_cmd(
            ["git", "status", "--porcelain", "config/targets.yaml", "parameters.py", _WORKFLOW_REL_PATH],
            root,
            timeout=10,
        )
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
            message="Ready" if has_remote else "No 'origin' remote configured",
        )
    except Exception as exc:
        return SyncStatus(is_git_repo=True, message=f"Error checking Git status: {exc}")


def pull_and_merge_state(
    repo_dir: str | Path,
    state_rel_path: str = "data/seen_offers.json",
) -> SyncActionResult:
    """Pulls remote updates while performing a conflict-free JSON merge on seen_offers.json."""
    root = Path(repo_dir)
    status = get_sync_status(root)
    if not status.is_git_repo:
        return SyncActionResult(False, "Git repository is not initialized yet.")
    if not status.has_remote:
        return SyncActionResult(False, "GitHub remote 'origin' is not configured yet.")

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
            return SyncActionResult(False, f"git fetch failed: {fetch_res.stderr.strip() or fetch_res.stdout.strip()}")

        # Temporarily restore HEAD copy of seen_offers.json to avoid rebase conflicts
        _run_cmd(["git", "checkout", "--", state_rel_path], root, timeout=10)
        checked_out = True

        branch = status.branch or "main"
        pull_res = _run_cmd(["git", "pull", "--rebase", "--autostash", "origin", branch], root, timeout=45)
        if pull_res.returncode != 0:
            _run_cmd(["git", "rebase", "--abort"], root, timeout=10)
            _restore_local()
            return SyncActionResult(False, f"git pull failed: {pull_res.stderr.strip() or pull_res.stdout.strip()}")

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
        return SyncActionResult(True, f"Cloud history synced successfully ({count} total items).")
    except Exception as exc:
        if checked_out:
            _restore_local()
        return SyncActionResult(False, f"Error syncing history: {exc}")


def publish_config(
    repo_dir: str | Path,
    config_rel_path: str = "config/targets.yaml",
    state_rel_path: str = "data/seen_offers.json",
    include_state: bool = False,
) -> SyncActionResult:
    """Syncs remote state, commits targets/parameters/workflow changes, and pushes to GitHub."""
    root = Path(repo_dir)
    status = get_sync_status(root)
    if not status.is_git_repo:
        return SyncActionResult(False, "Git repository is not initialized yet.")
    if not status.has_remote:
        return SyncActionResult(False, "GitHub remote 'origin' is not configured yet.")

    pull_res = pull_and_merge_state(root, state_rel_path=state_rel_path)
    if not pull_res.ok:
        return pull_res

    try:
        files_to_stage = [config_rel_path]
        if (root / "parameters.py").exists():
            files_to_stage.append("parameters.py")
        if (root / _WORKFLOW_REL_PATH).exists():
            files_to_stage.append(_WORKFLOW_REL_PATH)
        if include_state:
            files_to_stage.append(state_rel_path)

        add_res = _run_cmd(["git", "add", *files_to_stage], root, timeout=15)
        if add_res.returncode != 0:
            return SyncActionResult(False, f"git add failed: {add_res.stderr.strip()}")

        diff_res = _run_cmd(["git", "diff", "--cached", "--quiet"], root, timeout=10)
        if diff_res.returncode == 0:
            return SyncActionResult(True, "No pending changes to publish to GitHub.")

        commit_res = _run_cmd(
            ["git", "commit", "-m", "chore: update config and parameters via GUI"],
            root,
            timeout=20,
        )
        if commit_res.returncode != 0:
            return SyncActionResult(False, f"git commit failed: {commit_res.stderr.strip() or commit_res.stdout.strip()}")

        branch = status.branch or "main"
        push_res = _run_cmd(["git", "push", "origin", branch], root, timeout=45)
        if push_res.returncode != 0:
            return SyncActionResult(False, f"git push failed: {push_res.stderr.strip() or push_res.stdout.strip()}")

        return SyncActionResult(True, "Configuration and parameters published to GitHub!")
    except Exception as exc:
        return SyncActionResult(False, f"Error publishing to GitHub: {exc}")


def sync_telegram_secrets(repo_dir: str | Path, bot_token: str, chat_id: str) -> SyncActionResult:
    """Uploads TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID to GitHub Actions Secrets via stdin."""
    token = (bot_token or "").strip()
    cid = (chat_id or "").strip()
    if not token or not cid:
        return SyncActionResult(False, "Fill in TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID first.")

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
                return SyncActionResult(False, f"Failed to set secret {name}: {err or 'unknown error'}")
        return SyncActionResult(True, "Telegram secrets uploaded to GitHub Actions!")
    except FileNotFoundError:
        return SyncActionResult(False, "GitHub CLI (gh) not found in PATH.")
    except Exception as exc:
        safe = str(exc).replace(token, "[REDACTED]")
        return SyncActionResult(False, f"Error uploading secrets: {safe}")
