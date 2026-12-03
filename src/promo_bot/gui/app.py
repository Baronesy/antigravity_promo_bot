"""Janela principal CustomTkinter do Bot Monitor de Promoções."""

from __future__ import annotations

import logging
from pathlib import Path
import queue
import threading
from tkinter import messagebox
import customtkinter as ctk

from promo_bot.collectors.registry import get_collector
from promo_bot.config import load_config, save_config
from promo_bot.engine import run_cycle
from promo_bot.env_utils import load_local_env, read_telegram_env
from promo_bot.git_sync import get_sync_status, publish_config, pull_and_merge_state, sync_telegram_secrets
from promo_bot.gui.helpers import QueueLogHandler, parse_csv_keywords, slugify_rule_id
from promo_bot.gui.tabs.dashboard_tab import DashboardTab
from promo_bot.gui.tabs.history_tab import HistoryTab
from promo_bot.gui.tabs.rules_tab import RulesTab
from promo_bot.gui.tabs.settings_tab import SettingsTab
from promo_bot.gui.tabs.sources_tab import SourcesTab
from promo_bot.logging_utils import configure_logging
from promo_bot.models import SourceConfig
from promo_bot.notifiers.base import format_brl_currency
from promo_bot.notifiers.telegram import TelegramNotifier

__all__ = ["PromoBotApp", "launch_gui", "parse_csv_keywords", "slugify_rule_id"]


class PromoBotApp(ctk.CTk):
    """Aplicação desktop principal com 5 abas e execução em segundo plano."""

    def __init__(self, base_dir: str | Path | None = None) -> None:
        super().__init__()
        self.base_dir = Path(base_dir) if base_dir else Path.cwd()
        load_local_env(self.base_dir)

        self.config_path = self.base_dir / "config" / "targets.yaml"
        self.state_path = self.base_dir / "data" / "seen_offers.json"
        self.fixture_path = self.base_dir / "fixtures" / "sample_offers.json"
        self.config_data = load_config(self.config_path)

        self._log_queue: queue.Queue[str] = queue.Queue()
        self._log_handler = QueueLogHandler(self._log_queue)
        token, _ = read_telegram_env(self.base_dir)
        configure_logging(
            level=logging.INFO,
            extra_secrets=[token] if token else None,
            extra_handlers=[self._log_handler],
        )

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title("Bot Monitor de Promoções")
        self.geometry("1120x740")
        self.minsize(920, 620)

        self._build_layout()
        self.refresh_top_status()
        self._after_id = self.after(120, self._drain_log_queue)

    def _build_layout(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # Cabeçalho
        header = ctk.CTkFrame(self)
        header.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 4))
        header.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            header,
            text="🤖 Bot Monitor de Promoções",
            font=ctk.CTkFont(size=18, weight="bold"),
        ).grid(row=0, column=0, sticky="w", padx=12, pady=10)

        self.var_tg_badge = ctk.StringVar(value="Telegram: ...")
        self.lbl_tg_badge = ctk.CTkLabel(header, textvariable=self.var_tg_badge, font=ctk.CTkFont(size=12, weight="bold"))
        self.lbl_tg_badge.grid(row=0, column=1, sticky="e", padx=12)

        self.var_git_badge = ctk.StringVar(value="Git: ...")
        ctk.CTkLabel(header, textvariable=self.var_git_badge, font=ctk.CTkFont(size=12)).grid(
            row=0, column=2, padx=12
        )

        self.theme_switch = ctk.CTkSwitch(header, text="Modo Claro", command=self._toggle_theme)
        self.theme_switch.grid(row=0, column=3, padx=(4, 12))

        # Abas principais
        self.tabview = ctk.CTkTabview(self)
        self.tabview.grid(row=1, column=0, sticky="nsew", padx=10, pady=(4, 10))

        for name in ("Painel", "Regras", "Fontes", "Histórico", "Configurações"):
            self.tabview.add(name)

        self.dashboard_tab = DashboardTab(self.tabview.tab("Painel"), self)
        self.dashboard_tab.pack(fill="both", expand=True)

        self.rules_tab = RulesTab(self.tabview.tab("Regras"), self)
        self.rules_tab.pack(fill="both", expand=True)

        self.sources_tab = SourcesTab(self.tabview.tab("Fontes"), self)
        self.sources_tab.pack(fill="both", expand=True)

        self.history_tab = HistoryTab(self.tabview.tab("Histórico"), self)
        self.history_tab.pack(fill="both", expand=True)

        self.settings_tab = SettingsTab(self.tabview.tab("Configurações"), self)
        self.settings_tab.pack(fill="both", expand=True)

    def _toggle_theme(self) -> None:
        ctk.set_appearance_mode("light" if self.theme_switch.get() else "dark")

    def refresh_top_status(self) -> None:
        token, chat_id = read_telegram_env(self.base_dir)
        if token and chat_id:
            self.var_tg_badge.set("Telegram: Configurado ✅")
            self.lbl_tg_badge.configure(text_color="#4caf50")
        else:
            self.var_tg_badge.set("Telegram: Pendente ⚠️")
            self.lbl_tg_badge.configure(text_color="#ffb300")

        st = get_sync_status(self.base_dir)
        if st.is_git_repo and st.has_remote:
            self.var_git_badge.set(f"GitHub: {st.branch} ✅")
        elif st.is_git_repo:
            self.var_git_badge.set(f"Git local ({st.branch})")
        else:
            self.var_git_badge.set("Git: não iniciado")

    def persist_config(self) -> None:
        save_config(self.config_data, self.config_path)

    def _drain_log_queue(self) -> None:
        try:
            while True:
                line = self._log_queue.get_nowait()
                self.dashboard_tab.append_log(line)
        except queue.Empty:
            pass
        self._after_id = self.after(150, self._drain_log_queue)

    def _run_in_bg(self, target) -> None:
        threading.Thread(target=target, daemon=True).start()

    def start_cycle(self, dry_run: bool = False, use_fixture: bool = False, seed_baseline: bool = False) -> None:
        notifier = None
        if not dry_run and not seed_baseline:
            token, chat_id = read_telegram_env(self.base_dir)
            if not token or not chat_id:
                messagebox.showwarning(
                    "Telegram não configurado",
                    "Configure seu TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID na aba 'Configurações' primeiro "
                    "(ou use 'Simular Dry-Run').",
                )
                self.tabview.set("Configurações")
                return
            notifier = TelegramNotifier(
                token, chat_id, timeout=self.config_data.settings.request_timeout_seconds
            )

        self.dashboard_tab.set_busy(True)

        def worker() -> None:
            try:
                summary = run_cycle(
                    config=self.config_data,
                    state_path=self.state_path,
                    notifier=notifier,
                    dry_run=dry_run,
                    seed_baseline=seed_baseline,
                    fixture_override=self.fixture_path if use_fixture else None,
                )
                self.after(0, lambda: self._on_cycle_done(summary))
            except Exception as exc:
                self.after(0, lambda e=exc: self._on_bg_error("Erro na execução", e))

        self._run_in_bg(worker)

    def _on_cycle_done(self, summary) -> None:
        self.dashboard_tab.set_busy(False)
        self.dashboard_tab.display_summary(summary)
        self.history_tab.refresh_history()

    def _on_bg_error(self, title: str, exc: Exception) -> None:
        self.dashboard_tab.set_busy(False)
        messagebox.showerror(title, str(exc))

    def send_test_telegram(self) -> None:
        token, chat_id = read_telegram_env(self.base_dir)
        if not token or not chat_id:
            messagebox.showwarning("Telegram não configurado", "Preencha Token e Chat ID na aba Configurações.")
            self.tabview.set("Configurações")
            return

        self.dashboard_tab.set_busy(True)

        def worker() -> None:
            try:
                TelegramNotifier(token, chat_id).send_test_message()
                self.after(0, lambda: (self.dashboard_tab.set_busy(False), messagebox.showinfo("Sucesso", "Alerta de teste enviado ao Telegram!")))
            except Exception as exc:
                self.after(0, lambda e=exc: self._on_bg_error("Falha no Telegram", e))

        self._run_in_bg(worker)

    def test_single_source(self, source: SourceConfig) -> None:
        def worker() -> None:
            try:
                collector = get_collector(source.type)
                items = collector.collect(source, timeout=self.config_data.settings.request_timeout_seconds)
                lines = [f"Sucesso! {len(items)} ofertas coletadas de '{source.name}':\n"]
                for item in items[:5]:
                    lines.append(f"• {item.title[:80]} | {format_brl_currency(item.price)} | {item.store or '-'}")
                output = "\n".join(lines)
            except Exception as exc:
                output = f"Erro ao coletar '{source.name}': {type(exc).__name__}: {exc}"
            self.after(0, lambda out=output: self.sources_tab.set_test_output(out))

        self._run_in_bg(worker)

    def sync_pull_state(self) -> None:
        def worker() -> None:
            res = pull_and_merge_state(self.base_dir)
            def done() -> None:
                self.history_tab.refresh_history()
                self.settings_tab.refresh_values()
                self.refresh_top_status()
                if res.ok:
                    messagebox.showinfo("Sincronização", res.message)
                else:
                    messagebox.showwarning("Sincronização", res.message)
            self.after(0, done)

        self._run_in_bg(worker)

    def sync_publish_config(self) -> None:
        self.persist_config()

        def worker() -> None:
            res = publish_config(self.base_dir, include_state=False)
            def done() -> None:
                self.settings_tab.refresh_values()
                self.refresh_top_status()
                if res.ok:
                    messagebox.showinfo("Publicar no GitHub", res.message)
                else:
                    messagebox.showwarning("Publicar no GitHub", res.message)
            self.after(0, done)

        self._run_in_bg(worker)

    def sync_push_secrets(self, token: str, chat_id: str) -> None:
        def worker() -> None:
            res = sync_telegram_secrets(self.base_dir, token, chat_id)
            def done() -> None:
                if res.ok:
                    messagebox.showinfo("GitHub Secrets", res.message)
                else:
                    messagebox.showwarning("GitHub Secrets", res.message)
            self.after(0, done)

        self._run_in_bg(worker)

    def destroy(self) -> None:
        if getattr(self, "_after_id", None):
            try:
                self.after_cancel(self._after_id)
            except Exception:
                pass
        logging.getLogger("promo_bot").removeHandler(self._log_handler)
        super().destroy()


def launch_gui(base_dir: str | Path | None = None) -> None:
    """Inicia a janela principal CustomTkinter."""
    app = PromoBotApp(base_dir=base_dir)
    app.mainloop()
