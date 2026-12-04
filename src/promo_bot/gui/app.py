"""Main CustomTkinter desktop window for Promo Monitor Bot."""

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
from promo_bot.gui.tabs.parameters_tab import ParametersTab
from promo_bot.gui.tabs.rules_tab import RulesTab
from promo_bot.gui.tabs.settings_tab import SettingsTab
from promo_bot.gui.tabs.sources_tab import SourcesTab
from promo_bot.logging_utils import configure_logging, resolve_log_level
from promo_bot.models import SourceConfig
from promo_bot.notifiers.base import format_brl_currency
from promo_bot.notifiers.telegram import TelegramNotifier
from promo_bot.parameters_manager import (
    BotParameters,
    apply_parameters_to_settings,
    load_parameters,
    save_parameters,
)

__all__ = ["PromoBotApp", "launch_gui", "parse_csv_keywords", "slugify_rule_id"]


class PromoBotApp(ctk.CTk):
    """Desktop control panel with 6 tabs, background execution, and optional auto-monitor."""

    def __init__(self, base_dir: str | Path | None = None) -> None:
        super().__init__()
        self.base_dir = Path(base_dir) if base_dir else Path.cwd()
        load_local_env(self.base_dir)

        self.parameters = load_parameters(self.base_dir)
        self.config_path = self.base_dir / self.parameters.config_path
        self.state_path = self.base_dir / self.parameters.state_path
        self.fixture_path = self.base_dir / self.parameters.fixture_path
        self.config_data = load_config(self.config_path, defaults=self.parameters)

        self._log_queue: queue.Queue[str] = queue.Queue()
        self._log_handler = QueueLogHandler(self._log_queue)
        token, _ = read_telegram_env(self.base_dir)
        configure_logging(
            level=self.parameters.log_level,
            extra_secrets=[token] if token else None,
            extra_handlers=[self._log_handler],
        )

        ctk.set_appearance_mode(self.parameters.gui_appearance_mode)
        ctk.set_default_color_theme("blue")

        self.title("Promo Monitor Bot")
        self.geometry(f"{self.parameters.gui_window_width}x{self.parameters.gui_window_height}")
        self.minsize(920, 620)

        self._is_running_cycle = False
        self._auto_monitor_after_id: str | None = None

        self._build_layout()
        self.refresh_top_status()
        self._after_id = self.after(120, self._drain_log_queue)

        if self.parameters.auto_run_in_gui:
            self.set_auto_monitor(True, run_immediately=False)

    def _build_layout(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(self)
        header.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 4))
        header.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            header,
            text="🤖 Promo Monitor Bot",
            font=ctk.CTkFont(size=18, weight="bold"),
        ).grid(row=0, column=0, sticky="w", padx=12, pady=10)

        self.var_tg_badge = ctk.StringVar(value="Telegram: ...")
        self.lbl_tg_badge = ctk.CTkLabel(header, textvariable=self.var_tg_badge, font=ctk.CTkFont(size=12, weight="bold"))
        self.lbl_tg_badge.grid(row=0, column=1, sticky="e", padx=12)

        self.var_git_badge = ctk.StringVar(value="Git: ...")
        ctk.CTkLabel(header, textvariable=self.var_git_badge, font=ctk.CTkFont(size=12)).grid(
            row=0, column=2, padx=12
        )

        self.theme_switch = ctk.CTkSwitch(header, text="Light Mode", command=self._toggle_theme)
        if self.parameters.gui_appearance_mode == "light":
            self.theme_switch.select()
        self.theme_switch.grid(row=0, column=3, padx=(4, 12))

        self.tabview = ctk.CTkTabview(self)
        self.tabview.grid(row=1, column=0, sticky="nsew", padx=10, pady=(4, 10))

        for name in ("Dashboard", "Rules", "Sources", "History", "Parameters", "Settings"):
            self.tabview.add(name)

        self.dashboard_tab = DashboardTab(self.tabview.tab("Dashboard"), self)
        self.dashboard_tab.pack(fill="both", expand=True)

        self.rules_tab = RulesTab(self.tabview.tab("Rules"), self)
        self.rules_tab.pack(fill="both", expand=True)

        self.sources_tab = SourcesTab(self.tabview.tab("Sources"), self)
        self.sources_tab.pack(fill="both", expand=True)

        self.history_tab = HistoryTab(self.tabview.tab("History"), self)
        self.history_tab.pack(fill="both", expand=True)

        self.parameters_tab = ParametersTab(self.tabview.tab("Parameters"), self)
        self.parameters_tab.pack(fill="both", expand=True)

        self.settings_tab = SettingsTab(self.tabview.tab("Settings"), self)
        self.settings_tab.pack(fill="both", expand=True)

    def _toggle_theme(self) -> None:
        ctk.set_appearance_mode("light" if self.theme_switch.get() else "dark")

    def refresh_top_status(self) -> None:
        token, chat_id = read_telegram_env(self.base_dir)
        if token and chat_id:
            self.var_tg_badge.set("Telegram: Connected ✅")
            self.lbl_tg_badge.configure(text_color="#4caf50")
        else:
            self.var_tg_badge.set("Telegram: Pending ⚠️")
            self.lbl_tg_badge.configure(text_color="#ffb300")

        st = get_sync_status(self.base_dir)
        if st.is_git_repo and st.has_remote:
            self.var_git_badge.set(f"GitHub: {st.branch} ✅")
        elif st.is_git_repo:
            self.var_git_badge.set(f"Local Git ({st.branch})")
        else:
            self.var_git_badge.set("Git: not initialized")

    def persist_config(self) -> None:
        save_config(self.config_data, self.config_path)

    def save_parameters_and_apply(self, new_params: BotParameters) -> None:
        """Saves parameters.py, syncs workflow schedule & targets.yaml settings, and applies live."""
        self.parameters = new_params.normalized()
        save_parameters(self.parameters, self.base_dir, sync_workflow=True)

        self.config_path = self.base_dir / self.parameters.config_path
        self.state_path = self.base_dir / self.parameters.state_path
        self.fixture_path = self.base_dir / self.parameters.fixture_path
        self.config_data.settings = apply_parameters_to_settings(self.parameters, self.config_data.settings)
        self.persist_config()

        ctk.set_appearance_mode(self.parameters.gui_appearance_mode)
        if self.parameters.gui_appearance_mode == "light":
            self.theme_switch.select()
        elif self.parameters.gui_appearance_mode == "dark":
            self.theme_switch.deselect()

        logging.getLogger("promo_bot").setLevel(resolve_log_level(self.parameters.log_level))
        self.dashboard_tab.refresh_auto_monitor_label()
        if self._auto_monitor_after_id is not None:
            self._schedule_next_auto_run()

    def set_auto_monitor(self, enabled: bool, run_immediately: bool = False) -> None:
        """Enables or disables periodic background checks inside the GUI."""
        if self._auto_monitor_after_id is not None:
            try:
                self.after_cancel(self._auto_monitor_after_id)
            except Exception:
                pass
            self._auto_monitor_after_id = None

        if enabled:
            self._schedule_next_auto_run()
            if run_immediately and not self._is_running_cycle:
                self.start_cycle(dry_run=False, use_fixture=False)

    def _schedule_next_auto_run(self) -> None:
        if self._auto_monitor_after_id is not None:
            try:
                self.after_cancel(self._auto_monitor_after_id)
            except Exception:
                pass
        delay_ms = max(5, int(self.parameters.search_interval_minutes)) * 60 * 1000
        self._auto_monitor_after_id = self.after(delay_ms, self._tick_auto_monitor)

    def _tick_auto_monitor(self) -> None:
        self._auto_monitor_after_id = None
        if not bool(self.dashboard_tab.var_auto_monitor.get()):
            return
        if not self._is_running_cycle:
            token, chat_id = read_telegram_env(self.base_dir)
            self.start_cycle(dry_run=not (token and chat_id), use_fixture=False)
        self._schedule_next_auto_run()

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
        if self._is_running_cycle:
            return

        notifier = None
        if not dry_run and not seed_baseline:
            token, chat_id = read_telegram_env(self.base_dir)
            if not token or not chat_id:
                messagebox.showwarning(
                    "Telegram Not Configured",
                    "Configure TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in the 'Settings' tab first "
                    "(or run 'Dry-Run').",
                )
                self.tabview.set("Settings")
                return
            notifier = TelegramNotifier(
                token,
                chat_id,
                timeout=self.config_data.settings.request_timeout_seconds,
                min_interval_seconds=self.parameters.telegram_min_interval_seconds,
                retry_max_wait_seconds=self.parameters.telegram_retry_max_wait_seconds,
                disable_web_page_preview=self.parameters.disable_web_page_preview,
            )

        self._is_running_cycle = True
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
                    parameters=self.parameters,
                )
                self.after(0, lambda: self._on_cycle_done(summary))
            except Exception as exc:
                self.after(0, lambda e=exc: self._on_bg_error("Execution Error", e))

        self._run_in_bg(worker)

    def _on_cycle_done(self, summary) -> None:
        self._is_running_cycle = False
        self.dashboard_tab.set_busy(False)
        self.dashboard_tab.display_summary(summary)
        self.history_tab.refresh_history()

    def _on_bg_error(self, title: str, exc: Exception) -> None:
        self._is_running_cycle = False
        self.dashboard_tab.set_busy(False)
        messagebox.showerror(title, str(exc))

    def send_test_telegram(self) -> None:
        token, chat_id = read_telegram_env(self.base_dir)
        if not token or not chat_id:
            messagebox.showwarning("Telegram Not Configured", "Enter Token and Chat ID in the Settings tab.")
            self.tabview.set("Settings")
            return

        self.dashboard_tab.set_busy(True)

        def worker() -> None:
            try:
                TelegramNotifier(
                    token,
                    chat_id,
                    timeout=self.parameters.request_timeout_seconds,
                    min_interval_seconds=self.parameters.telegram_min_interval_seconds,
                    retry_max_wait_seconds=self.parameters.telegram_retry_max_wait_seconds,
                    disable_web_page_preview=self.parameters.disable_web_page_preview,
                ).send_test_message()
                self.after(
                    0,
                    lambda: (
                        self.dashboard_tab.set_busy(False),
                        messagebox.showinfo("Success", "Test alert sent to Telegram!"),
                    ),
                )
            except Exception as exc:
                self.after(0, lambda e=exc: self._on_bg_error("Telegram Error", e))

        self._run_in_bg(worker)

    def test_single_source(self, source: SourceConfig) -> None:
        def worker() -> None:
            try:
                collector = get_collector(source.type, parameters=self.parameters)
                items = collector.collect(source, timeout=self.config_data.settings.request_timeout_seconds)
                lines = [f"Success! Collected {len(items)} offers from '{source.name}':\n"]
                for item in items[:5]:
                    lines.append(f"• {item.title[:80]} | {format_brl_currency(item.price)} | {item.store or '-'}")
                output = "\n".join(lines)
            except Exception as exc:
                output = f"Error collecting '{source.name}': {type(exc).__name__}: {exc}"
            self.after(0, lambda out=output: self.sources_tab.set_test_output(out))

        self._run_in_bg(worker)

    def sync_pull_state(self) -> None:
        def worker() -> None:
            res = pull_and_merge_state(self.base_dir, state_rel_path=self.parameters.state_path)

            def done() -> None:
                self.history_tab.refresh_history()
                self.settings_tab.refresh_values()
                self.refresh_top_status()
                if res.ok:
                    messagebox.showinfo("Cloud Sync", res.message)
                else:
                    messagebox.showwarning("Cloud Sync", res.message)

            self.after(0, done)

        self._run_in_bg(worker)

    def sync_publish_config(self) -> None:
        self.persist_config()

        def worker() -> None:
            res = publish_config(
                self.base_dir,
                config_rel_path=self.parameters.config_path,
                state_rel_path=self.parameters.state_path,
                include_state=False,
            )

            def done() -> None:
                self.settings_tab.refresh_values()
                self.refresh_top_status()
                if res.ok:
                    messagebox.showinfo("Publish to GitHub", res.message)
                else:
                    messagebox.showwarning("Publish to GitHub", res.message)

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
        for attr in ("_after_id", "_auto_monitor_after_id"):
            after_id = getattr(self, attr, None)
            if after_id:
                try:
                    self.after_cancel(after_id)
                except Exception:
                    pass
                setattr(self, attr, None)
        logging.getLogger("promo_bot").removeHandler(self._log_handler)
        super().destroy()


def launch_gui(base_dir: str | Path | None = None) -> None:
    """Starts the CustomTkinter desktop GUI."""
    app = PromoBotApp(base_dir=base_dir)
    app.mainloop()
