"""Main CustomTkinter desktop window for Antigravity Promo Bot."""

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
from promo_bot.gui.theme import (
    ACCENT_CYAN,
    ACCENT_PRIMARY,
    ACCENT_PRIMARY_HOVER,
    BG_APP,
    BG_CARD_ALT,
    BG_SIDEBAR,
    BORDER,
    DANGER,
    NAV_ACTIVE_TEXT,
    NEUTRAL_BTN,
    NEUTRAL_BTN_HOVER,
    SIDEBAR_ACTIVE_BG,
    SIDEBAR_HOVER_BG,
    SUCCESS,
    TEXT_MUTED,
    TEXT_PRIMARY,
    get_icon_ico_path,
    load_logo_ctk_image,
    ui_font,
)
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

_VIEW_META = {
    "Dashboard": ("Deal Radar & Live Console", "Run live scans, dry-runs, and monitor matched hardware or product deals."),
    "Rules": ("Filtering Rules", "Create keyword, exclusion, price, and discount rules for any product category."),
    "Sources": ("Deal Sources", "Manage built-in Brazilian hardware stores, Telegram channels, and custom feeds."),
    "History": ("Alert History", "Inspect already-notified deals, open links, or reset items for re-testing."),
    "Parameters": ("Runtime Parameters", "Customize intervals, retention, alert caps, HTTP retries, and GUI preferences."),
    "Settings": ("Telegram & Cloud Sync", "Configure your Telegram bot credentials (.env) and sync with GitHub Actions."),
}


class PromoBotApp(ctk.CTk):
    """Modern sidebar-driven desktop control center for Antigravity Promo Bot."""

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

        self.title("Antigravity Promo Bot")
        self.geometry(f"{self.parameters.gui_window_width}x{self.parameters.gui_window_height}")
        self.minsize(980, 660)
        self.configure(fg_color=BG_APP)

        ico_path = get_icon_ico_path(self.base_dir)
        if ico_path is not None:
            try:
                self.iconbitmap(str(ico_path))
            except Exception:
                pass

        self.sidebar_logo = load_logo_ctk_image(self.base_dir, size=(60, 60))
        self.hero_logo = load_logo_ctk_image(self.base_dir, size=(84, 84))

        self._is_running_cycle = False
        self._auto_monitor_after_id: str | None = None
        self._toast_after_id: str | None = None
        self._active_view = "Dashboard"
        self._nav_buttons: dict[str, ctk.CTkButton] = {}
        self._views: dict[str, ctk.CTkFrame] = {}

        self._build_layout()
        self.refresh_top_status()
        self.refresh_nav_badges()
        self.select_view("Dashboard")
        self._after_id = self.after(120, self._drain_log_queue)

        if self.parameters.auto_run_in_gui:
            self.set_auto_monitor(True, run_immediately=False)

    def _build_layout(self) -> None:
        self.grid_columnconfigure(0, weight=0, minsize=240)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._build_sidebar()
        self._build_main_area()

    def _build_sidebar(self) -> None:
        sidebar = ctk.CTkFrame(
            self,
            width=240,
            corner_radius=0,
            fg_color=BG_SIDEBAR,
            border_width=0,
        )
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_propagate(False)
        sidebar.grid_columnconfigure(0, weight=1)
        sidebar.grid_rowconfigure(2, weight=1)

        # Brand header with Antigravity artwork
        brand = ctk.CTkFrame(sidebar, fg_color="transparent")
        brand.grid(row=0, column=0, sticky="ew", padx=14, pady=(16, 10))
        brand.grid_columnconfigure(1, weight=1)

        if self.sidebar_logo is not None:
            ctk.CTkLabel(brand, text="", image=self.sidebar_logo).grid(row=0, column=0, rowspan=2, padx=(0, 10))
        else:
            ctk.CTkLabel(brand, text="🤖", font=ui_font(28)).grid(row=0, column=0, rowspan=2, padx=(0, 10))

        ctk.CTkLabel(
            brand,
            text="Antigravity",
            font=ui_font(18, "bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        ).grid(row=0, column=1, sticky="sw")
        ctk.CTkLabel(
            brand,
            text="PROMO BOT",
            font=ui_font(11, "bold"),
            text_color=ACCENT_CYAN,
            anchor="w",
        ).grid(row=1, column=1, sticky="nw")

        ctk.CTkFrame(sidebar, height=1, fg_color=BORDER).grid(row=1, column=0, sticky="ew", padx=14, pady=(2, 10))

        # Navigation stack
        nav_frame = ctk.CTkFrame(sidebar, fg_color="transparent")
        nav_frame.grid(row=2, column=0, sticky="new", padx=10)
        nav_frame.grid_columnconfigure(0, weight=1)

        nav_items = [
            ("Dashboard", "⚡  Dashboard"),
            ("Rules", "🎯  Rules"),
            ("Sources", "🌐  Sources"),
            ("History", "🕒  History"),
            ("Parameters", "🎛  Parameters"),
            ("Settings", "⚙  Settings"),
        ]
        for idx, (key, label) in enumerate(nav_items):
            btn = ctk.CTkButton(
                nav_frame,
                text=label,
                anchor="w",
                height=40,
                corner_radius=10,
                font=ui_font(13, "bold"),
                fg_color="transparent",
                hover_color=SIDEBAR_HOVER_BG,
                text_color=TEXT_PRIMARY,
                command=lambda k=key: self.select_view(k),
            )
            btn.grid(row=idx, column=0, sticky="ew", pady=3)
            self._nav_buttons[key] = btn

        # Bottom status & quick actions dock
        footer = ctk.CTkFrame(sidebar, fg_color="transparent")
        footer.grid(row=3, column=0, sticky="ew", padx=12, pady=(8, 14))
        footer.grid_columnconfigure(0, weight=1)

        ctk.CTkFrame(footer, height=1, fg_color=BORDER).grid(row=0, column=0, sticky="ew", pady=(0, 10))

        self.var_tg_badge = ctk.StringVar(value="● Telegram: ...")
        self.btn_tg_pill = ctk.CTkButton(
            footer,
            textvariable=self.var_tg_badge,
            height=30,
            corner_radius=8,
            fg_color=BG_CARD_ALT,
            hover_color=SIDEBAR_HOVER_BG,
            font=ui_font(11, "bold"),
            anchor="w",
            command=lambda: self.select_view("Settings"),
        )
        self.btn_tg_pill.grid(row=1, column=0, sticky="ew", pady=(0, 6))

        self.var_git_badge = ctk.StringVar(value="Git: ...")
        ctk.CTkLabel(
            footer,
            textvariable=self.var_git_badge,
            font=ui_font(11),
            text_color=TEXT_MUTED,
            anchor="w",
        ).grid(row=2, column=0, sticky="ew", padx=4, pady=(0, 8))

        self.btn_quick_push = ctk.CTkButton(
            footer,
            text="☁ Push to GitHub",
            height=32,
            corner_radius=8,
            font=ui_font(12, "bold"),
            fg_color=ACCENT_PRIMARY,
            hover_color=ACCENT_PRIMARY_HOVER,
            command=self.sync_publish_config,
        )
        self.btn_quick_push.grid(row=3, column=0, sticky="ew", pady=(0, 10))

        self.theme_seg = ctk.CTkSegmentedButton(
            footer,
            values=["Dark", "Light"],
            command=self._on_theme_segment,
            font=ui_font(11, "bold"),
            height=28,
        )
        self.theme_seg.set("Light" if self.parameters.gui_appearance_mode == "light" else "Dark")
        self.theme_seg.grid(row=4, column=0, sticky="ew")

    def _build_main_area(self) -> None:
        main = ctk.CTkFrame(self, fg_color="transparent", corner_radius=0)
        main.grid(row=0, column=1, sticky="nsew", padx=16, pady=(14, 12))
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(2, weight=1)

        # Page header + activity bar
        header = ctk.CTkFrame(main, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        header.grid_columnconfigure(0, weight=1)

        self.var_page_title = ctk.StringVar(value="Deal Radar & Live Console")
        self.var_page_subtitle = ctk.StringVar(value="")

        ctk.CTkLabel(
            header,
            textvariable=self.var_page_title,
            font=ui_font(20, "bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkLabel(
            header,
            textvariable=self.var_page_subtitle,
            font=ui_font(12),
            text_color=TEXT_MUTED,
            anchor="w",
        ).grid(row=1, column=0, sticky="w")

        self.activity_bar = ctk.CTkProgressBar(main, height=3, mode="indeterminate", progress_color=ACCENT_CYAN)
        self.activity_bar.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        self.activity_bar.set(0)

        # Stacked view container
        self.view_container = ctk.CTkFrame(main, fg_color="transparent")
        self.view_container.grid(row=2, column=0, sticky="nsew")
        self.view_container.grid_columnconfigure(0, weight=1)
        self.view_container.grid_rowconfigure(0, weight=1)

        self.dashboard_tab = DashboardTab(self.view_container, self)
        self.rules_tab = RulesTab(self.view_container, self)
        self.sources_tab = SourcesTab(self.view_container, self)
        self.history_tab = HistoryTab(self.view_container, self)
        self.parameters_tab = ParametersTab(self.view_container, self)
        self.settings_tab = SettingsTab(self.view_container, self)

        self._views = {
            "Dashboard": self.dashboard_tab,
            "Rules": self.rules_tab,
            "Sources": self.sources_tab,
            "History": self.history_tab,
            "Parameters": self.parameters_tab,
            "Settings": self.settings_tab,
        }
        for frame in self._views.values():
            frame.grid(row=0, column=0, sticky="nsew")

        # Non-intrusive toast notification banner (hidden until show_toast)
        self.toast_frame = ctk.CTkFrame(
            main,
            corner_radius=10,
            fg_color=BG_CARD_ALT,
            border_width=1,
            border_color=BORDER,
            height=38,
        )
        self.toast_frame.grid_columnconfigure(0, weight=1)
        self.var_toast = ctk.StringVar(value="")
        self.lbl_toast = ctk.CTkLabel(
            self.toast_frame,
            textvariable=self.var_toast,
            font=ui_font(12, "bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        )
        self.lbl_toast.grid(row=0, column=0, sticky="ew", padx=14, pady=6)
        ctk.CTkButton(
            self.toast_frame,
            text="✕",
            width=26,
            height=24,
            corner_radius=6,
            fg_color="transparent",
            hover_color=SIDEBAR_HOVER_BG,
            text_color=TEXT_MUTED,
            command=self._hide_toast,
        ).grid(row=0, column=1, padx=(0, 8), pady=6)

    def select_view(self, name: str) -> None:
        """Switches active main view and updates sidebar highlight and header."""
        if name not in self._views:
            return
        self._active_view = name
        self._views[name].tkraise()

        title, subtitle = _VIEW_META.get(name, (name, ""))
        self.var_page_title.set(title)
        self.var_page_subtitle.set(subtitle)

        for key, btn in self._nav_buttons.items():
            if key == name:
                btn.configure(fg_color=SIDEBAR_ACTIVE_BG, text_color=NAV_ACTIVE_TEXT)
            else:
                btn.configure(fg_color="transparent", text_color=TEXT_PRIMARY)

    def _on_theme_segment(self, value: str) -> None:
        ctk.set_appearance_mode("light" if value.lower() == "light" else "dark")

    def _set_activity_running(self, running: bool) -> None:
        if running:
            self.activity_bar.start()
        else:
            self.activity_bar.stop()
            self.activity_bar.set(0)

    def show_toast(self, message: str, kind: str = "info", duration_ms: int = 4500) -> None:
        """Displays a non-blocking status banner at the bottom of the window."""
        if self._toast_after_id is not None:
            try:
                self.after_cancel(self._toast_after_id)
            except Exception:
                pass
            self._toast_after_id = None

        border_map = {
            "success": SUCCESS,
            "error": DANGER,
            "warning": ("#D97706", "#F59E0B"),
            "info": ACCENT_CYAN,
        }
        prefix_map = {"success": "✓  ", "error": "✕  ", "warning": "⚠  ", "info": "ℹ  "}
        self.toast_frame.configure(border_color=border_map.get(kind, ACCENT_CYAN))
        self.var_toast.set(f"{prefix_map.get(kind, '')}{message}")
        self.toast_frame.grid(row=3, column=0, sticky="ew", pady=(8, 0))
        if duration_ms > 0:
            self._toast_after_id = self.after(duration_ms, self._hide_toast)

    def _hide_toast(self) -> None:
        self._toast_after_id = None
        self.toast_frame.grid_forget()

    def refresh_nav_badges(self) -> None:
        """Updates rule/source active counts in sidebar navigation and dashboard hero."""
        rules_on = sum(1 for r in self.config_data.rules if r.enabled)
        rules_total = len(self.config_data.rules)
        src_on = sum(1 for s in self.config_data.sources if s.enabled)
        src_total = len(self.config_data.sources)

        if "Rules" in self._nav_buttons:
            self._nav_buttons["Rules"].configure(text=f"🎯  Rules  ({rules_on}/{rules_total})")
        if "Sources" in self._nav_buttons:
            self._nav_buttons["Sources"].configure(text=f"🌐  Sources  ({src_on}/{src_total})")
        if hasattr(self, "dashboard_tab"):
            self.dashboard_tab.refresh_hero_subtitle()

    def refresh_top_status(self) -> None:
        token, chat_id = read_telegram_env(self.base_dir)
        if token and chat_id:
            self.var_tg_badge.set("● Telegram Ready")
            self.btn_tg_pill.configure(text_color=SUCCESS)
        else:
            self.var_tg_badge.set("● Setup Telegram")
            self.btn_tg_pill.configure(text_color=("#D97706", "#F59E0B"))

        st = get_sync_status(self.base_dir)
        if st.is_git_repo and st.has_remote:
            self.var_git_badge.set(f"● GitHub: {st.branch}")
        elif st.is_git_repo:
            self.var_git_badge.set(f"● Local Git ({st.branch})")
        else:
            self.var_git_badge.set("● Git: not initialized")

    def persist_config(self) -> None:
        save_config(self.config_data, self.config_path)
        self.refresh_nav_badges()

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
        self.theme_seg.set("Light" if self.parameters.gui_appearance_mode == "light" else "Dark")

        logging.getLogger("promo_bot").setLevel(resolve_log_level(self.parameters.log_level))
        self.dashboard_tab.refresh_auto_monitor_label()
        self.dashboard_tab.refresh_hero_subtitle()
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
            self.show_toast(
                f"Auto-Monitor enabled (every {self.parameters.search_interval_minutes} min).",
                kind="info",
            )
            if run_immediately and not self._is_running_cycle:
                self.start_cycle(dry_run=False, use_fixture=False)
        else:
            self.show_toast("Auto-Monitor paused.", kind="info")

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
                    "Configure TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in Settings first "
                    "(or run Dry-Run).",
                )
                self.select_view("Settings")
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
        self._set_activity_running(True)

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
        self._set_activity_running(False)
        self.dashboard_tab.display_summary(summary)
        self.history_tab.refresh_history()
        mode_lbl = "Dry-run" if summary.dry_run else "Live scan"
        self.show_toast(
            f"{mode_lbl} complete: {summary.total_collected} scanned, {summary.total_matched} eligible, {summary.alerts_sent} sent.",
            kind="success" if summary.sources_failed == 0 else "warning",
        )

    def _on_bg_error(self, title: str, exc: Exception) -> None:
        self._is_running_cycle = False
        self.dashboard_tab.set_busy(False)
        self._set_activity_running(False)
        self.show_toast(f"{title}: {exc}", kind="error")
        messagebox.showerror(title, str(exc))

    def send_test_telegram(self) -> None:
        token, chat_id = read_telegram_env(self.base_dir)
        if not token or not chat_id:
            messagebox.showwarning("Telegram Not Configured", "Enter Token and Chat ID in the Settings view.")
            self.select_view("Settings")
            return

        self.dashboard_tab.set_busy(True)
        self._set_activity_running(True)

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
                        self._set_activity_running(False),
                        self.show_toast("Test alert sent to Telegram!", kind="success"),
                    ),
                )
            except Exception as exc:
                self.after(0, lambda e=exc: self._on_bg_error("Telegram Error", e))

        self._run_in_bg(worker)

    def test_single_source(self, source: SourceConfig) -> None:
        self._set_activity_running(True)

        def worker() -> None:
            try:
                collector = get_collector(source.type, parameters=self.parameters)
                items = collector.collect(source, timeout=self.config_data.settings.request_timeout_seconds)
                lines = [f"Success! Collected {len(items)} offers from '{source.name}':\n"]
                for item in items[:5]:
                    lines.append(f"• {item.title[:80]} | {format_brl_currency(item.price)} | {item.store or '-'}")
                output = "\n".join(lines)
                ok = True
            except Exception as exc:
                output = f"Error collecting '{source.name}': {type(exc).__name__}: {exc}"
                ok = False

            def done() -> None:
                self._set_activity_running(False)
                self.sources_tab.set_test_output(output)
                self.show_toast(
                    f"Source '{source.name}' test {'passed' if ok else 'failed'}.",
                    kind="success" if ok else "error",
                )

            self.after(0, done)

        self._run_in_bg(worker)

    def sync_pull_state(self) -> None:
        self._set_activity_running(True)

        def worker() -> None:
            res = pull_and_merge_state(self.base_dir, state_rel_path=self.parameters.state_path)

            def done() -> None:
                self._set_activity_running(False)
                self.history_tab.refresh_history()
                self.settings_tab.refresh_values()
                self.refresh_top_status()
                self.show_toast(res.message, kind="success" if res.ok else "warning")

            self.after(0, done)

        self._run_in_bg(worker)

    def sync_publish_config(self) -> None:
        self.persist_config()
        self._set_activity_running(True)

        def worker() -> None:
            res = publish_config(
                self.base_dir,
                config_rel_path=self.parameters.config_path,
                state_rel_path=self.parameters.state_path,
                include_state=False,
            )

            def done() -> None:
                self._set_activity_running(False)
                self.settings_tab.refresh_values()
                self.refresh_top_status()
                self.show_toast(res.message, kind="success" if res.ok else "warning")

            self.after(0, done)

        self._run_in_bg(worker)

    def sync_push_secrets(self, token: str, chat_id: str) -> None:
        self._set_activity_running(True)

        def worker() -> None:
            res = sync_telegram_secrets(self.base_dir, token, chat_id)

            def done() -> None:
                self._set_activity_running(False)
                self.show_toast(res.message, kind="success" if res.ok else "error")

            self.after(0, done)

        self._run_in_bg(worker)

    def destroy(self) -> None:
        for attr in ("_after_id", "_auto_monitor_after_id", "_toast_after_id"):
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
    """Starts the Antigravity Promo Bot desktop GUI."""
    app = PromoBotApp(base_dir=base_dir)
    app.mainloop()
