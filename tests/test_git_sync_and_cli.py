import json
from pathlib import Path
import subprocess
from unittest.mock import MagicMock

from promo_bot.cli import main as cli_main
from promo_bot.env_utils import read_telegram_env, save_telegram_env
from promo_bot.git_sync import publish_config, pull_and_merge_state, sync_telegram_secrets


def _git(cwd: Path, *args: str) -> str:
    res = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        check=True,
        capture_output=True,
        text=True,
    )
    return res.stdout.strip()


def test_env_utils_save_and_read_preserves_other_keys(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text("OTHER_KEY=hello\n", encoding="utf-8")

    save_telegram_env(tmp_path, "123:ABC", "999888")
    token, chat_id = read_telegram_env(tmp_path)
    assert token == "123:ABC"
    assert chat_id == "999888"
    content = env_file.read_text(encoding="utf-8")
    assert "OTHER_KEY=hello" in content


def test_git_sync_merges_remote_seen_offers_without_conflict(tmp_path: Path):
    remote_bare = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", str(remote_bare)], check=True, capture_output=True)

    # Repo 1 (simula usuário local)
    local_repo = tmp_path / "local"
    subprocess.run(["git", "clone", str(remote_bare), str(local_repo)], check=True, capture_output=True)
    _git(local_repo, "config", "user.email", "test@example.com")
    _git(local_repo, "config", "user.name", "Tester")
    _git(local_repo, "checkout", "-b", "main")
    (local_repo / "config").mkdir()
    (local_repo / "data").mkdir()
    (local_repo / "config" / "targets.yaml").write_text("settings: {}\n", encoding="utf-8")
    (local_repo / "data" / "seen_offers.json").write_text(
        json.dumps({"version": 1, "items": {"base:1": {"offer_id": "base:1", "last_price": 100.0, "last_notified_at": "2026-12-01T10:00:00+00:00"}}}),
        encoding="utf-8",
    )
    _git(local_repo, "add", ".")
    _git(local_repo, "commit", "-m", "init")
    _git(local_repo, "push", "-u", "origin", "main")

    # Repo 2 (simula GitHub Actions commitando novo item em data/seen_offers.json)
    ci_repo = tmp_path / "ci"
    subprocess.run(["git", "clone", "-b", "main", str(remote_bare), str(ci_repo)], check=True, capture_output=True)
    _git(ci_repo, "config", "user.email", "bot@example.com")
    _git(ci_repo, "config", "user.name", "Bot")
    (ci_repo / "data" / "seen_offers.json").write_text(
        json.dumps({
            "version": 1,
            "items": {
                "base:1": {"offer_id": "base:1", "last_price": 100.0, "last_notified_at": "2026-12-01T10:00:00+00:00"},
                "cloud:2": {"offer_id": "cloud:2", "last_price": 250.0, "last_notified_at": "2026-12-02T10:00:00+00:00"},
            },
        }),
        encoding="utf-8",
    )
    _git(ci_repo, "add", "data/seen_offers.json")
    _git(ci_repo, "commit", "-m", "chore: cloud update")
    _git(ci_repo, "push", "origin", "main")

    # Usuário local também alterou seen_offers.json e config/targets.yaml
    (local_repo / "data" / "seen_offers.json").write_text(
        json.dumps({
            "version": 1,
            "items": {
                "base:1": {"offer_id": "base:1", "last_price": 100.0, "last_notified_at": "2026-12-01T10:00:00+00:00"},
                "local:3": {"offer_id": "local:3", "last_price": 350.0, "last_notified_at": "2026-12-03T10:00:00+00:00"},
            },
        }),
        encoding="utf-8",
    )
    (local_repo / "config" / "targets.yaml").write_text("settings:\n  retention_days: 14\n", encoding="utf-8")

    res_pull = pull_and_merge_state(local_repo)
    assert res_pull.ok is True
    merged = json.loads((local_repo / "data" / "seen_offers.json").read_text(encoding="utf-8"))
    assert set(merged["items"].keys()) == {"base:1", "cloud:2", "local:3"}

    res_pub = publish_config(local_repo, include_state=True)
    assert res_pub.ok is True
    _git(ci_repo, "pull", "origin", "main")
    assert "retention_days: 14" in (ci_repo / "config" / "targets.yaml").read_text(encoding="utf-8")


def test_sync_telegram_secrets_passes_secrets_via_stdin(monkeypatch, tmp_path: Path):
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        m = MagicMock()
        m.returncode = 0
        m.stdout = ""
        m.stderr = ""
        return m

    monkeypatch.setattr("promo_bot.git_sync.subprocess.run", fake_run)
    res = sync_telegram_secrets(tmp_path, "999:SECRET_TOK", "555111")
    assert res.ok is True
    assert len(calls) == 2
    for cmd, kwargs in calls:
        assert "999:SECRET_TOK" not in " ".join(cmd)
        assert "555111" not in " ".join(cmd)
        assert kwargs.get("input") in ("999:SECRET_TOK", "555111")


def test_cli_run_fixture_dry_run(tmp_path: Path, capsys):
    state_file = tmp_path / "seen.json"
    exit_code = cli_main([
        "run",
        "--config", "config/targets.yaml",
        "--state", str(state_file),
        "--fixture", "fixtures/sample_offers.json",
        "--dry-run",
    ])
    assert exit_code == 0
    out = capsys.readouterr().out
    assert "eligible=" in out.lower() and "summary:" in out.lower()


def test_cli_sync_schedule(tmp_path: Path, monkeypatch, capsys):
    wf_dir = tmp_path / ".github" / "workflows"
    wf_dir.mkdir(parents=True)
    wf_file = wf_dir / "monitor.yml"
    wf_file.write_text("on:\n  schedule:\n    - cron: '*/30 * * * *'\n", encoding="utf-8")
    (tmp_path / "parameters.py").write_text("SEARCH_INTERVAL_MINUTES = 15\n", encoding="utf-8")

    monkeypatch.chdir(tmp_path)
    exit_code = cli_main(["sync-schedule"])
    assert exit_code == 0
    assert "- cron: '*/15 * * * *'" in wf_file.read_text(encoding="utf-8")
    assert "*/15 * * * *" in capsys.readouterr().out


def test_cli_send_test_works_with_dry_run(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:ABC")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "999")
    called = []
    monkeypatch.setattr(
        "promo_bot.cli.TelegramNotifier.send_test_message",
        lambda self: called.append(True),
    )

    state_file = tmp_path / "seen.json"
    exit_code = cli_main([
        "run",
        "--config", "config/targets.yaml",
        "--state", str(state_file),
        "--fixture", "fixtures/sample_offers.json",
        "--dry-run",
        "--send-test",
    ])
    assert exit_code == 0
    assert called == [True]
    # Dry-run não deve gravar ofertas no state_file
    assert not state_file.exists()


def test_pull_and_merge_restores_local_state_on_pull_failure(tmp_path: Path, monkeypatch):
    (tmp_path / ".git").mkdir()
    (tmp_path / "data").mkdir()
    state_file = tmp_path / "data" / "seen_offers.json"
    local_payload = {"version": 1, "items": {"local:keep": {"offer_id": "local:keep", "last_price": 123.0}}}
    state_file.write_text(json.dumps(local_payload), encoding="utf-8")

    def fake_run(args, cwd, timeout=30, stdin_text=None):
        m = MagicMock()
        if args[:2] == ["git", "rev-parse"]:
            m.returncode, m.stdout, m.stderr = 0, "main", ""
        elif args[:2] == ["git", "remote"]:
            m.returncode, m.stdout, m.stderr = 0, "https://github.com/u/r.git", ""
        elif args[:2] == ["git", "status"]:
            m.returncode, m.stdout, m.stderr = 0, "", ""
        elif args[:2] == ["gh", "auth"]:
            m.returncode, m.stdout, m.stderr = 0, "", ""
        elif args[:2] == ["git", "fetch"]:
            m.returncode, m.stdout, m.stderr = 0, "", ""
        elif args[:2] == ["git", "checkout"]:
            # Simula sobrescrita pelo checkout antes da falha do pull
            state_file.write_text('{"version": 1, "items": {}}', encoding="utf-8")
            m.returncode, m.stdout, m.stderr = 0, "", ""
        elif args[:2] == ["git", "pull"]:
            m.returncode, m.stdout, m.stderr = 1, "", "fatal: network error"
        else:
            m.returncode, m.stdout, m.stderr = 0, "", ""
        return m

    monkeypatch.setattr("promo_bot.git_sync._run_cmd", fake_run)
    res = pull_and_merge_state(tmp_path)
    assert res.ok is False
    restored = json.loads(state_file.read_text(encoding="utf-8"))
    assert "local:keep" in restored["items"]
