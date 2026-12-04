"""Dashboard tab: manual run, dry-run, auto-monitor, metrics, deals list, and live log."""

from __future__ import annotations

import webbrowser
import customtkinter as ctk

from promo_bot.models import RunSummary
from promo_bot.notifiers.base import format_brl_currency


class DashboardTab(ctk.CTkFrame):
    """Main operational dashboard for running checks and inspecting matched deals."""

    def __init__(self, master, app) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app
        self._build_ui()

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)
        self.grid_rowconfigure(3, weight=1)

        actions = ctk.CTkFrame(self)
        actions.grid(row=0, column=0, sticky="ew", padx=6, pady=(6, 4))

        self.btn_run_live = ctk.CTkButton(
            actions,
            text="▶ Run Now (Live)",
            fg_color="#1f6aa5",
            command=lambda: self.app.start_cycle(dry_run=False, use_fixture=False),
        )
        self.btn_run_live.pack(side="left", padx=6, pady=8)

        self.btn_dry_run = ctk.CTkButton(
            actions,
            text="🧪 Dry-Run",
            fg_color="#2e7d32",
            hover_color="#1b5e20",
            command=lambda: self.app.start_cycle(dry_run=True, use_fixture=False),
        )
        self.btn_dry_run.pack(side="left", padx=6, pady=8)

        self.btn_fixture = ctk.CTkButton(
            actions,
            text="📦 Run Fixture",
            fg_color="#5c6bc0",
            command=lambda: self.app.start_cycle(dry_run=True, use_fixture=True),
        )
        self.btn_fixture.pack(side="left", padx=6, pady=8)

        self.btn_test_tg = ctk.CTkButton(
            actions,
            text="📨 Test Alert",
            fg_color="#6d4c41",
            command=self.app.send_test_telegram,
        )
        self.btn_test_tg.pack(side="left", padx=6, pady=8)

        self.var_auto_monitor = ctk.BooleanVar(value=self.app.parameters.auto_run_in_gui)
        self.auto_switch = ctk.CTkSwitch(
            actions,
            text=f"Auto-Monitor ({self.app.parameters.search_interval_minutes}m)",
            variable=self.var_auto_monitor,
            command=self._toggle_auto_monitor,
        )
        self.auto_switch.pack(side="left", padx=(10, 6), pady=8)

        self.btn_seed = ctk.CTkButton(
            actions,
            text="👁 Mark Current Seen",
            fg_color="#546e7a",
            command=lambda: self.app.start_cycle(dry_run=False, seed_baseline=True),
        )
        self.btn_seed.pack(side="right", padx=6, pady=8)

        self._action_buttons = [
            self.btn_run_live,
            self.btn_dry_run,
            self.btn_fixture,
            self.btn_test_tg,
            self.btn_seed,
        ]

        # Metric cards
        metrics = ctk.CTkFrame(self)
        metrics.grid(row=1, column=0, sticky="ew", padx=6, pady=4)
        for col in range(6):
            metrics.grid_columnconfigure(col, weight=1)

        self._metric_vars: dict[str, ctk.StringVar] = {}
        cards = [
            ("sources_ok", "Sources OK"),
            ("sources_failed", "Source Errors"),
            ("collected", "Collected"),
            ("matched", "Eligible"),
            ("duplicates", "Duplicates"),
            ("sent", "Sent"),
        ]
        for idx, (key, label) in enumerate(cards):
            card = ctk.CTkFrame(metrics)
            card.grid(row=0, column=idx, sticky="ew", padx=4, pady=6)
            var = ctk.StringVar(value="-")
            self._metric_vars[key] = var
            ctk.CTkLabel(card, text=label, font=ctk.CTkFont(size=11)).pack(pady=(4, 0))
            ctk.CTkLabel(card, textvariable=var, font=ctk.CTkFont(size=18, weight="bold")).pack(pady=(0, 4))

        # Matched offers list
        offers_box = ctk.CTkFrame(self)
        offers_box.grid(row=2, column=0, sticky="nsew", padx=6, pady=4)
        offers_box.grid_columnconfigure(0, weight=1)
        offers_box.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            offers_box,
            text="Eligible Deals from Last Run",
            font=ctk.CTkFont(size=13, weight="bold"),
        ).grid(row=0, column=0, sticky="w", padx=10, pady=(6, 2))

        self.offers_scroll = ctk.CTkScrollableFrame(offers_box, height=180)
        self.offers_scroll.grid(row=1, column=0, sticky="nsew", padx=8, pady=(0, 8))
        self.offers_scroll.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            self.offers_scroll,
            text="Click 'Dry-Run' or 'Run Fixture' to preview matching deals here.",
            text_color="gray",
        ).grid(row=0, column=0, sticky="w", padx=6, pady=8)

        # Live log console
        log_box = ctk.CTkFrame(self)
        log_box.grid(row=3, column=0, sticky="nsew", padx=6, pady=(4, 6))
        log_box.grid_columnconfigure(0, weight=1)
        log_box.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            log_box,
            text="Live Execution Log",
            font=ctk.CTkFont(size=13, weight="bold"),
        ).grid(row=0, column=0, sticky="w", padx=10, pady=(6, 2))

        self.log_text = ctk.CTkTextbox(log_box, height=140, state="disabled")
        self.log_text.grid(row=1, column=0, sticky="nsew", padx=8, pady=(0, 8))

    def _toggle_auto_monitor(self) -> None:
        self.app.set_auto_monitor(bool(self.var_auto_monitor.get()))

    def refresh_auto_monitor_label(self) -> None:
        self.auto_switch.configure(text=f"Auto-Monitor ({self.app.parameters.search_interval_minutes}m)")

    def set_busy(self, busy: bool) -> None:
        state = "disabled" if busy else "normal"
        for btn in self._action_buttons:
            btn.configure(state=state)

    def append_log(self, line: str) -> None:
        self.log_text.configure(state="normal")
        self.log_text.insert("end", line + "\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def display_summary(self, summary: RunSummary) -> None:
        self._metric_vars["sources_ok"].set(str(summary.sources_ok))
        self._metric_vars["sources_failed"].set(str(summary.sources_failed))
        self._metric_vars["collected"].set(str(summary.total_collected))
        self._metric_vars["matched"].set(str(summary.total_matched))
        self._metric_vars["duplicates"].set(str(summary.duplicates_skipped))
        self._metric_vars["sent"].set(str(summary.alerts_sent))

        for child in self.offers_scroll.winfo_children():
            child.destroy()

        if not summary.matched_offers:
            ctk.CTkLabel(
                self.offers_scroll,
                text="No new eligible deals found in this cycle.",
                text_color="gray",
            ).grid(row=0, column=0, sticky="w", padx=6, pady=8)
            return

        for idx, item in enumerate(summary.matched_offers):
            row_frame = ctk.CTkFrame(self.offers_scroll)
            row_frame.grid(row=idx, column=0, sticky="ew", padx=4, pady=3)
            row_frame.grid_columnconfigure(0, weight=1)

            offer = item.offer
            price_str = format_brl_currency(offer.price)
            disc_str = f" (-{offer.discount_percent:g}%)" if offer.discount_percent else ""
            drop_tag = " [PRICE DROP]" if item.is_price_drop else ""
            store_str = offer.store or offer.source_name
            rules_str = ", ".join(item.matched_rules)

            text = f"{offer.title}\n{price_str}{disc_str}{drop_tag}  •  {store_str}  •  Rule: {rules_str}"
            ctk.CTkLabel(row_frame, text=text, justify="left", anchor="w", wraplength=680).grid(
                row=0, column=0, sticky="w", padx=8, pady=6
            )
            ctk.CTkButton(
                row_frame,
                text="Open Link",
                width=95,
                command=lambda u=offer.url: webbrowser.open(u),
            ).grid(row=0, column=1, padx=8, pady=6)
