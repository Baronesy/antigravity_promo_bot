"""Interface de linha de comando (CLI) do Bot Monitor de Promoções."""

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
from promo_bot.notifiers.telegram import TelegramNotifier, detect_telegram_chat_id


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="promo_bot", description="Bot Monitor de Promoções")
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="Executa um ciclo de coleta e alertas")
    run_p.add_argument("--config", default="config/targets.yaml", help="Caminho para targets.yaml")
    run_p.add_argument("--state", default="data/seen_offers.json", help="Caminho para seen_offers.json")
    run_p.add_argument("--dry-run", action="store_true", help="Simula sem enviar alertas nem salvar estado")
    run_p.add_argument("--seed-baseline", action="store_true", help="Marca elegíveis atuais como vistas sem enviar")
    run_p.add_argument("--fixture", default=None, help="Usa arquivo JSON fixture em vez das fontes online")
    run_p.add_argument("--send-test", action="store_true", help="Envia também um alerta de teste no Telegram")
    run_p.add_argument("--limit", type=int, default=None, help="Sobrescreve max_alerts_per_run")
    run_p.add_argument("--verbose", action="store_true", help="Mostra logs detalhados (DEBUG)")

    sub.add_parser("setup", help="Assistente interativo para configurar credenciais do Telegram no .env")
    sub.add_parser("test-telegram", help="Envia uma mensagem de teste usando as credenciais configuradas")
    sub.add_parser("gui", help="Abre a interface gráfica desktop")
    return parser


def _cmd_setup(base_dir: Path) -> int:
    print("=== Configuração do Telegram (.env local) ===")
    token = getpass("Cole seu TELEGRAM_BOT_TOKEN (oculto ao digitar): ").strip()
    if not token:
        print("Token vazio. Operação cancelada.")
        return 1

    print("\nSe ainda não enviou /start para seu bot no Telegram, faça isso agora.")
    detect = input("Tentar detectar seu Chat ID automaticamente? [S/n]: ").strip().lower()
    chat_id = ""
    if detect in ("", "s", "sim", "y", "yes"):
        try:
            chats = detect_telegram_chat_id(token)
            if chats:
                print("\nChats encontrados:")
                for idx, ch in enumerate(chats, start=1):
                    print(f"  {idx}. {ch['label']} (ID: {ch['chat_id']}, tipo: {ch['type']})")
                choice = input("Escolha o número (ou Enter para usar o #1): ").strip()
                selected = chats[int(choice) - 1] if choice.isdigit() and 1 <= int(choice) <= len(chats) else chats[0]
                chat_id = selected["chat_id"]
            else:
                print("Nenhuma mensagem recente encontrada no bot.")
        except Exception as exc:
            print(f"Aviso ao detectar Chat ID: {exc}")

    if not chat_id:
        chat_id = input("Digite seu TELEGRAM_CHAT_ID manualmente: ").strip()
    if not chat_id:
        print("Chat ID vazio. Operação cancelada.")
        return 1

    env_path = save_telegram_env(base_dir, token, chat_id)
    print(f"Credenciais salvas em {env_path} (ignorado pelo Git).")

    send_now = input("Enviar mensagem de teste no Telegram agora? [S/n]: ").strip().lower()
    if send_now in ("", "s", "sim", "y", "yes"):
        TelegramNotifier(token, chat_id).send_test_message()
        print("Mensagem de teste enviada com sucesso!")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    base_dir = Path.cwd()
    load_local_env(base_dir)
    parser = _build_parser()
    args = parser.parse_args(argv)

    token, chat_id = read_telegram_env(base_dir)
    configure_logging(
        level=logging.DEBUG if getattr(args, "verbose", False) else logging.INFO,
        extra_secrets=[token] if token else None,
    )

    if args.command == "setup":
        return _cmd_setup(base_dir)

    if args.command == "gui":
        from promo_bot.gui.app import launch_gui

        launch_gui(base_dir=base_dir)
        return 0

    if args.command == "test-telegram":
        if not token or not chat_id:
            print("TELEGRAM_BOT_TOKEN ou TELEGRAM_CHAT_ID não configurados. Execute 'python -m promo_bot setup'.")
            return 1
        TelegramNotifier(token, chat_id).send_test_message()
        print("Mensagem de teste enviada com sucesso para o Telegram!")
        return 0

    if args.command == "run":
        cfg = load_config(args.config)
        needs_notifier = (not args.dry_run and not args.seed_baseline) or args.send_test
        notifier = None
        if needs_notifier:
            if not token or not chat_id:
                print(
                    "Credenciais do Telegram ausentes (TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID). "
                    "Use --dry-run (sem --send-test) ou configure via 'python -m promo_bot setup'."
                )
                return 1
            notifier = TelegramNotifier(token, chat_id, timeout=cfg.settings.request_timeout_seconds)
            if args.send_test:
                notifier.send_test_message()
                print("Mensagem de teste enviada para o Telegram.")

        summary = run_cycle(
            config=cfg,
            state_path=args.state,
            notifier=notifier if (not args.dry_run and not args.seed_baseline) else None,
            dry_run=args.dry_run,
            seed_baseline=args.seed_baseline,
            fixture_override=args.fixture,
            limit_override=args.limit,
        )
        print(
            f"\nResumo: fontes_ok={summary.sources_ok} | fontes_erro={summary.sources_failed} | "
            f"coletadas={summary.total_collected} | elegíveis={summary.total_matched} | "
            f"duplicadas={summary.duplicates_skipped} | enviadas={summary.alerts_sent} | "
            f"na_fila={summary.alerts_deferred}"
        )
        for item in summary.matched_offers[:10]:
            p = f"R$ {item.offer.price:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") if item.offer.price else "s/ preço"
            print(f"  - [{item.offer.source_name}] {item.offer.title} | {p} | regras={', '.join(item.matched_rules)}")
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
