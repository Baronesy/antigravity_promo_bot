"""Parameters view: edit all customizable settings from parameters.py and sync workflow schedule."""

from __future__ import annotations

from tkinter import messagebox
import customtkinter as ctk

from promo_bot.gui.theme import (
    ACCENT_CYAN,
    BG_CARD_ALT,
    NEUTRAL_BTN,
    NEUTRAL_BTN_HOVER,
    SUCCESS,
    SUCCESS_HOVER,
    TEXT_MUTED,
    TEXT_PRIMARY,
    make_card,
    ui_font,
)
from promo_bot.parameters_manager import BotParameters, minutes_to_cron


class ParametersTab(ctk.CTkFrame):
    """Card-based visual editor for every customizable setting in parameters.py."""

    def __init__(self, master, app) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app
        self._build_ui()
        self.refresh_values()

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        scroll.grid(row=0, column=0, sticky="nsew")
        scroll.grid_columnconfigure(0, weight=1)

        # 1. Scheduling & Auto-Monitor
        sched = make_card(scroll, corner_radius=12)
        sched.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        sched.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(sched, text="1. Scheduling & GUI Auto-Monitor", font=ui_font(14, "bold"), text_color=TEXT_PRIMARY).grid(
            row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(12, 6)
        )

        self.var_interval = ctk.StringVar()
        self.var_custom_cron = ctk.StringVar()
        self.var_cron_preview = ctk.StringVar(value="Effective GitHub Actions cron (UTC): */30 * * * *")
        self.var_auto_run_gui = ctk.BooleanVar(value=False)

        self.var_interval.trace_add("write", lambda *_: self._update_cron_preview())
        self.var_custom_cron.trace_add("write", lambda *_: self._update_cron_preview())

        ctk.CTkLabel(sched, text="Search interval (minutes, min 5)", font=ui_font(12), text_color=TEXT_MUTED).grid(
            row=1, column=0, sticky="w", padx=14, pady=4
        )
        ctk.CTkEntry(sched, textvariable=self.var_interval, width=140, height=32).grid(
            row=1, column=1, sticky="w", padx=14, pady=4
        )

        ctk.CTkLabel(sched, text="Custom UTC cron (optional 5-field)", font=ui_font(12), text_color=TEXT_MUTED).grid(
            row=2, column=0, sticky="w", padx=14, pady=4
        )
        ctk.CTkEntry(
            sched, textvariable=self.var_custom_cron, placeholder_text="Leave empty to derive from minutes", height=32
        ).grid(row=2, column=1, sticky="ew", padx=14, pady=4)

        cron_pill = ctk.CTkFrame(sched, fg_color=BG_CARD_ALT, corner_radius=8)
        cron_pill.grid(row=3, column=0, columnspan=2, sticky="ew", padx=14, pady=(6, 4))
        ctk.CTkLabel(
            cron_pill,
            textvariable=self.var_cron_preview,
            font=ui_font(12, "bold"),
            text_color=ACCENT_CYAN,
        ).pack(anchor="w", padx=10, pady=6)

        ctk.CTkSwitch(
            sched,
            text="Start Auto-Monitor automatically when desktop GUI opens",
            variable=self.var_auto_run_gui,
            font=ui_font(12),
            progress_color=SUCCESS,
        ).grid(row=4, column=0, columnspan=2, sticky="w", padx=14, pady=(4, 12))

        # 2. Deduplication & Alert Limits
        dedup = make_card(scroll, corner_radius=12)
        dedup.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        dedup.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(dedup, text="2. Deduplication & Alert Limits", font=ui_font(14, "bold"), text_color=TEXT_PRIMARY).grid(
            row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(12, 6)
        )

        self.var_retention = ctk.StringVar()
        self.var_prune_days = ctk.StringVar()
        self.var_price_drop = ctk.StringVar()
        self.var_max_alerts = ctk.StringVar()
        self.var_overflow_notice = ctk.BooleanVar(value=True)

        for row_i, (label, var) in enumerate(
            [
                ("Retention window before re-alerting (days)", self.var_retention),
                ("Prune history entries older than (days)", self.var_prune_days),
                ("Re-notify on price drop >= (%)", self.var_price_drop),
                ("Max alerts per run", self.var_max_alerts),
            ],
            start=1,
        ):
            ctk.CTkLabel(dedup, text=label, font=ui_font(12), text_color=TEXT_MUTED).grid(
                row=row_i, column=0, sticky="w", padx=14, pady=4
            )
            ctk.CTkEntry(dedup, textvariable=var, width=140, height=32).grid(
                row=row_i, column=1, sticky="w", padx=14, pady=4
            )

        ctk.CTkSwitch(
            dedup,
            text="Send Telegram notice when overflow deals are queued",
            variable=self.var_overflow_notice,
            font=ui_font(12),
            progress_color=SUCCESS,
        ).grid(row=5, column=0, columnspan=2, sticky="w", padx=14, pady=(6, 12))

        # 3. Telegram Delivery
        tg = make_card(scroll, corner_radius=12)
        tg.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        tg.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(tg, text="3. Telegram Delivery", font=ui_font(14, "bold"), text_color=TEXT_PRIMARY).grid(
            row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(12, 6)
        )

        self.var_tg_channel = ctk.StringVar()
        self.var_tg_interval = ctk.StringVar()
        self.var_tg_retry_wait = ctk.StringVar()
        self.var_tg_no_preview = ctk.BooleanVar(value=False)

        for row_i, (label, var) in enumerate(
            [
                ("Notification channel", self.var_tg_channel),
                ("Min delay between messages (seconds)", self.var_tg_interval),
                ("Max wait on HTTP 429 retry (seconds)", self.var_tg_retry_wait),
            ],
            start=1,
        ):
            ctk.CTkLabel(tg, text=label, font=ui_font(12), text_color=TEXT_MUTED).grid(
                row=row_i, column=0, sticky="w", padx=14, pady=4
            )
            ctk.CTkEntry(tg, textvariable=var, width=160, height=32).grid(
                row=row_i, column=1, sticky="w", padx=14, pady=4
            )

        ctk.CTkSwitch(
            tg,
            text="Disable link web page preview in Telegram messages",
            variable=self.var_tg_no_preview,
            font=ui_font(12),
            progress_color=SUCCESS,
        ).grid(row=4, column=0, columnspan=2, sticky="w", padx=14, pady=(6, 12))

        # 4. HTTP & Collector Defaults
        http_card = make_card(scroll, corner_radius=12)
        http_card.grid(row=3, column=0, sticky="ew", pady=(0, 10))
        http_card.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(http_card, text="4. HTTP & Collector Defaults", font=ui_font(14, "bold"), text_color=TEXT_PRIMARY).grid(
            row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(12, 6)
        )

        self.var_timeout = ctk.StringVar()
        self.var_retries = ctk.StringVar()
        self.var_backoff = ctk.StringVar()
        self.var_kabum_page = ctk.StringVar()
        self.var_kabum_unavail = ctk.BooleanVar(value=False)
        self.var_user_agent = ctk.StringVar()
        self.var_accept_lang = ctk.StringVar()

        for row_i, (label, var, wide) in enumerate(
            [
                ("Request timeout (seconds)", self.var_timeout, False),
                ("HTTP transient max retries", self.var_retries, False),
                ("HTTP retry backoff factor", self.var_backoff, False),
                ("KaBuM default page size (1-100)", self.var_kabum_page, False),
                ("Default User-Agent", self.var_user_agent, True),
                ("Default Accept-Language", self.var_accept_lang, True),
            ],
            start=1,
        ):
            ctk.CTkLabel(http_card, text=label, font=ui_font(12), text_color=TEXT_MUTED).grid(
                row=row_i, column=0, sticky="w", padx=14, pady=4
            )
            if wide:
                ctk.CTkEntry(http_card, textvariable=var, height=32).grid(
                    row=row_i, column=1, sticky="ew", padx=14, pady=4
                )
            else:
                ctk.CTkEntry(http_card, textvariable=var, width=140, height=32).grid(
                    row=row_i, column=1, sticky="w", padx=14, pady=4
                )

        ctk.CTkSwitch(
            http_card,
            text="Include out-of-stock KaBuM items by default",
            variable=self.var_kabum_unavail,
            font=ui_font(12),
            progress_color=SUCCESS,
        ).grid(row=7, column=0, columnspan=2, sticky="w", padx=14, pady=(6, 12))

        # 5. Paths, Logging & GUI
        app_card = make_card(scroll, corner_radius=12)
        app_card.grid(row=4, column=0, sticky="ew", pady=(0, 6))
        app_card.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(app_card, text="5. Paths, Logging & Appearance", font=ui_font(14, "bold"), text_color=TEXT_PRIMARY).grid(
            row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(12, 6)
        )

        self.var_log_level = ctk.StringVar(value="INFO")
        self.var_theme = ctk.StringVar(value="dark")
        self.var_win_w = ctk.StringVar()
        self.var_win_h = ctk.StringVar()
        self.var_cfg_path = ctk.StringVar()
        self.var_state_path = ctk.StringVar()
        self.var_fixture_path = ctk.StringVar()

        ctk.CTkLabel(app_card, text="Log level", font=ui_font(12), text_color=TEXT_MUTED).grid(
            row=1, column=0, sticky="w", padx=14, pady=4
        )
        ctk.CTkOptionMenu(app_card, variable=self.var_log_level, values=["DEBUG", "INFO", "WARNING", "ERROR"], height=32).grid(
            row=1, column=1, sticky="w", padx=14, pady=4
        )

        ctk.CTkLabel(app_card, text="GUI theme", font=ui_font(12), text_color=TEXT_MUTED).grid(
            row=2, column=0, sticky="w", padx=14, pady=4
        )
        ctk.CTkOptionMenu(app_card, variable=self.var_theme, values=["dark", "light", "system"], height=32).grid(
            row=2, column=1, sticky="w", padx=14, pady=4
        )

        for row_i, (label, var, wide) in enumerate(
            [
                ("Window width (px)", self.var_win_w, False),
                ("Window height (px)", self.var_win_h, False),
                ("Targets config path", self.var_cfg_path, True),
                ("Seen offers state path", self.var_state_path, True),
                ("Sample fixture path", self.var_fixture_path, True),
            ],
            start=3,
        ):
            ctk.CTkLabel(app_card, text=label, font=ui_font(12), text_color=TEXT_MUTED).grid(
                row=row_i, column=0, sticky="w", padx=14, pady=4
            )
            if wide:
                ctk.CTkEntry(app_card, textvariable=var, height=32).grid(
                    row=row_i, column=1, sticky="ew", padx=14, pady=4
                )
            else:
                ctk.CTkEntry(app_card, textvariable=var, width=140, height=32).grid(
                    row=row_i, column=1, sticky="w", padx=14, pady=4
                )
        ctk.CTkFrame(app_card, height=8, fg_color="transparent").grid(row=8, column=0)

        # Sticky bottom action bar
        actions = ctk.CTkFrame(self, fg_color="transparent")
        actions.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        ctk.CTkButton(
            actions,
            text="💾 Save Parameters & Sync Workflow",
            height=36,
            corner_radius=8,
            font=ui_font(13, "bold"),
            fg_color=SUCCESS,
            hover_color=SUCCESS_HOVER,
            command=self._save,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            actions,
            text="↺ Reset to Defaults",
            height=36,
            corner_radius=8,
            font=ui_font(12),
            fg_color=NEUTRAL_BTN,
            hover_color=NEUTRAL_BTN_HOVER,
            command=self._reset_defaults,
        ).pack(side="left")

    def _update_cron_preview(self) -> None:
        try:
            mins = int(self.var_interval.get().strip() or 30)
            cron = minutes_to_cron(mins, self.var_custom_cron.get())
            self.var_cron_preview.set(f"Effective GitHub Actions cron (UTC): {cron}")
        except Exception as exc:
            self.var_cron_preview.set(f"Invalid schedule: {exc}")

    def _populate(self, p: BotParameters) -> None:
        self.var_interval.set(str(p.search_interval_minutes))
        self.var_custom_cron.set(p.custom_schedule_cron)
        self.var_auto_run_gui.set(p.auto_run_in_gui)
        self.var_retention.set(str(p.retention_days))
        self.var_prune_days.set(str(p.history_prune_days))
        self.var_price_drop.set(str(p.price_drop_renotify_percent))
        self.var_max_alerts.set(str(p.max_alerts_per_run))
        self.var_overflow_notice.set(p.send_overflow_notice)
        self.var_tg_channel.set(p.notification_channel)
        self.var_tg_interval.set(str(p.telegram_min_interval_seconds))
        self.var_tg_retry_wait.set(str(p.telegram_retry_max_wait_seconds))
        self.var_tg_no_preview.set(p.disable_web_page_preview)
        self.var_timeout.set(str(p.request_timeout_seconds))
        self.var_retries.set(str(p.http_max_retries))
        self.var_backoff.set(str(p.http_retry_backoff_factor))
        self.var_kabum_page.set(str(p.kabum_default_page_size))
        self.var_kabum_unavail.set(p.kabum_include_unavailable)
        self.var_user_agent.set(p.default_user_agent)
        self.var_accept_lang.set(p.default_accept_language)
        self.var_log_level.set(p.log_level)
        self.var_theme.set(p.gui_appearance_mode)
        self.var_win_w.set(str(p.gui_window_width))
        self.var_win_h.set(str(p.gui_window_height))
        self.var_cfg_path.set(p.config_path)
        self.var_state_path.set(p.state_path)
        self.var_fixture_path.set(p.fixture_path)
        self._update_cron_preview()

    def refresh_values(self) -> None:
        self._populate(self.app.parameters)

    def _reset_defaults(self) -> None:
        self._populate(BotParameters())
        self.app.show_toast("Loaded defaults into form (click Save to apply).", kind="info")

    def _save(self) -> None:
        try:
            interval = int(self.var_interval.get().strip())
            custom_cron = self.var_custom_cron.get().strip()
            cron_expr = minutes_to_cron(interval, custom_cron)
            new_params = BotParameters(
                search_interval_minutes=interval,
                custom_schedule_cron=custom_cron,
                auto_run_in_gui=bool(self.var_auto_run_gui.get()),
                retention_days=int(self.var_retention.get().strip()),
                history_prune_days=int(self.var_prune_days.get().strip()),
                price_drop_renotify_percent=float(self.var_price_drop.get().strip().replace(",", ".")),
                notification_channel=self.var_tg_channel.get().strip() or "telegram",
                max_alerts_per_run=int(self.var_max_alerts.get().strip()),
                send_overflow_notice=bool(self.var_overflow_notice.get()),
                telegram_min_interval_seconds=float(self.var_tg_interval.get().strip().replace(",", ".")),
                telegram_retry_max_wait_seconds=int(self.var_tg_retry_wait.get().strip()),
                disable_web_page_preview=bool(self.var_tg_no_preview.get()),
                request_timeout_seconds=int(self.var_timeout.get().strip()),
                http_max_retries=int(self.var_retries.get().strip()),
                http_retry_backoff_factor=float(self.var_backoff.get().strip().replace(",", ".")),
                default_user_agent=self.var_user_agent.get().strip(),
                default_accept_language=self.var_accept_lang.get().strip(),
                kabum_default_page_size=int(self.var_kabum_page.get().strip()),
                kabum_include_unavailable=bool(self.var_kabum_unavail.get()),
                config_path=self.var_cfg_path.get().strip() or "config/targets.yaml",
                state_path=self.var_state_path.get().strip() or "data/seen_offers.json",
                fixture_path=self.var_fixture_path.get().strip() or "fixtures/sample_offers.json",
                gui_appearance_mode=self.var_theme.get().strip().lower(),
                gui_window_width=int(self.var_win_w.get().strip()),
                gui_window_height=int(self.var_win_h.get().strip()),
                log_level=self.var_log_level.get().strip().upper(),
            ).normalized()
        except ValueError as exc:
            messagebox.showwarning("Validation Error", f"Please check your inputs:\n{exc}")
            return

        self.app.save_parameters_and_apply(new_params)
        self.refresh_values()
        self.app.show_toast(
            f"Parameters saved and workflow cron updated to '{cron_expr}'.",
            kind="success",
        )
