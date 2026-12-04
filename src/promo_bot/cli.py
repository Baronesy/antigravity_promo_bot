"""Command-line interface (CLI) for Promo Monitor Bot."""

from __future__ import annotations

import argparse
from getpass import getpass
import logging
from pathlib import Path
import sys
from typing import Sequence

from promo_bot.config import load_config
from promo_bot.engine import run_cycle
from promo_bot.env_utils import load_local_env, read_telegram_env, save_telegram_env
from promo_bot.logging_utils import configure_logging
from promo_bot.notifiers.base import format_brl_currency
from promo_bot.notifiers.telegram import TelegramNotifier, detect_telegram_chat_id
from promo_bot.parameters_manager import load_parameters, minutes_to_cron, update_workflow_cron


def _build_parser(default_config: str, default_state: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="promo_bot", description="Promo Monitor Bot")
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="Run one collection and notification cycle")
    run_p.add_argument("--config", default=default_config, help="Path to targets.yaml")
    run_p.add_argument("--state", default=default_state, help="Path to seen_offers.json")
    run_p.add_argument("--dry-run", action="store_true", help="Simulate without sending alerts or saving state")
    run_p.add_argument("--seed-baseline", action="store_true", help="Mark current eligible deals as seen without sending")
    run_p.add_argument("--fixture", default=None, help="Use a local JSON fixture file instead of live sources")
    run_p.add_argument("--send-test", action="store_true", help="Send a Telegram test alert on startup")
    run_p.add_argument("--limit", type=int, default=None, help="Override max_alerts_per_run")
    run_p.add_argument("--verbose", action="store_true", help="Enable DEBUG logging")

    sub.add_parser("setup", help="Interactive wizard to configure Telegram credentials in .env")
    sub.add_parser("test-telegram", help="Send a test alert using configured Telegram credentials")
    sub.add_parser("sync-schedule", help="Sync GitHub Actions cron schedule from parameters.py")
    sub.add_parser("gui", help="Launch the desktop GUI")
    return parser


def _cmd_setup(base_dir: Path) -> int:
    print("=== Telegram Setup (local .env) ===")
    token = getpass("Paste your TELEGRAM_BOT_TOKEN (hidden while typing): ").strip()
    if not token:
        print("Empty token. Setup cancelled.")
        return 1

    print("\nIf you have not sent /start to your bot on Telegram yet, do so now.")
    detect = input("Try detecting your Chat ID automatically? [Y/n]: ").strip().lower()
    chat_id = ""
    if detect in ("", "y", "yes", "s", "sim"):
        try:
            chats = detect_telegram_chat_id(token)
            if chats:
                print("\nDetected chats:")
                for idx, ch in enumerate(chats, start=1):
                    print(f"  {idx}. {ch['label']} (ID: {ch['chat_id']}, type: {ch['type']})")
                choice = input("Choose number (or press Enter for #1): ").strip()
                selected = chats[int(choice) - 1] if choice.isdigit() and 1 <= int(choice) <= len(chats) else chats[0]
                chat_id = selected["chat_id"]
            else:
                print("No recent messages found for this bot.")
        except Exception as exc:
            print(f"Warning while detecting Chat ID: {exc}")

    if not chat_id:
        chat_id = input("Enter your TELEGRAM_CHAT_ID manually: ").strip()
    if not chat_id:
        print("Empty Chat ID. Setup cancelled.")
        return 1

    env_path = save_telegram_env(base_dir, token, chat_id)
    print(f"Credentials saved to {env_path} (ignored by Git).")

    send_now = input("Send a Telegram test message now? [Y/n]: ").strip().lower()
    if send_now in ("", "y", "yes", "s", "sim"):
        TelegramNotifier(token, chat_id).send_test_message()
        print("Test message sent successfully!")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    base_dir = Path.cwd()
    load_local_env(base_dir)
    params = load_parameters(base_dir)
    parser = _build_parser(params.config_path, params.state_path)
    args = parser.parse_args(argv)

    token, chat_id = read_telegram_env(base_dir)
    log_level = logging.DEBUG if getattr(args, "verbose", False) else params.log_level
    configure_logging(
        level=log_level,
        extra_secrets=[token] if token else None,
    )

    if args.command == "setup":
        return _cmd_setup(base_dir)

    if args.command == "gui":
        from promo_bot.gui.app import launch_gui

        launch_gui(base_dir=base_dir)
        return 0

    if args.command == "sync-schedule":
        cron_expr = minutes_to_cron(params.search_interval_minutes, params.custom_schedule_cron)
        wf_path = base_dir / ".github" / "workflows" / "monitor.yml"
        changed = update_workflow_cron(wf_path, cron_expr)
        print(
            f"Workflow schedule {'updated' if changed else 'already up to date'}: '{cron_expr}' ({wf_path})"
        )
        return 0

    if args.command == "test-telegram":
        if not token or not chat_id:
            print("TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID is missing. Run 'python -m promo_bot setup'.")
            return 1
        TelegramNotifier(
            token,
            chat_id,
            timeout=params.request_timeout_seconds,
            min_interval_seconds=params.telegram_min_interval_seconds,
            retry_max_wait_seconds=params.telegram_retry_max_wait_seconds,
            disable_web_page_preview=params.disable_web_page_preview,
        ).send_test_message()
        print("Test message sent successfully to Telegram!")
        return 0

    if args.command == "run":
        cfg = load_config(args.config, defaults=params)
        needs_notifier = (not args.dry_run and not args.seed_baseline) or args.send_test
        notifier = None
        if needs_notifier:
            if not token or not chat_id:
                print(
                    "Telegram credentials missing (TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID). "
                    "Use --dry-run (without --send-test) or configure via 'python -m promo_bot setup'."
                )
                return 1
            notifier = TelegramNotifier(
                token,
                chat_id,
                timeout=cfg.settings.request_timeout_seconds,
                min_interval_seconds=params.telegram_min_interval_seconds,
                retry_max_wait_seconds=params.telegram_retry_max_wait_seconds,
                disable_web_page_preview=params.disable_web_page_preview,
            )
            if args.send_test:
                notifier.send_test_message()
                print("Test message sent to Telegram.")

        summary = run_cycle(
            config=cfg,
            state_path=args.state,
            notifier=notifier if (not args.dry_run and not args.seed_baseline) else None,
            dry_run=args.dry_run,
            seed_baseline=args.seed_baseline,
            fixture_override=args.fixture,
            limit_override=args.limit,
            parameters=params,
        )
        print(
            f"\nSummary: sources_ok={summary.sources_ok} | sources_failed={summary.sources_failed} | "
            f"collected={summary.total_collected} | eligible={summary.total_matched} | "
            f"duplicates={summary.duplicates_skipped} | sent={summary.alerts_sent} | "
            f"queued={summary.alerts_deferred}"
        )
        for item in summary.matched_offers[:10]:
            p = format_brl_currency(item.offer.price)
            print(f"  - [{item.offer.source_name}] {item.offer.title} | {p} | rules={', '.join(item.matched_rules)}")
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
