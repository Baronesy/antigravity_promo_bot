"""Dashboard view: Hero brand card, KPI stats, deal cards, and live console."""

from __future__ import annotations

import webbrowser
import customtkinter as ctk

from promo_bot.gui.theme import (
    ACCENT_AMBER,
    ACCENT_AMBER_HOVER,
    ACCENT_CYAN,
    ACCENT_PRIMARY,
    ACCENT_PRIMARY_HOVER,
    ACCENT_VIOLET,
    ACCENT_VIOLET_HOVER,
    BG_CARD_ALT,
    BG_CONSOLE,
    BORDER,
    DANGER,
    NEUTRAL_BTN,
    NEUTRAL_BTN_HOVER,
    SUCCESS,
    SUCCESS_HOVER,
    TEXT_CONSOLE,
    TEXT_MUTED,
    TEXT_PRIMARY,
    make_card,
    make_pill,
    ui_font,
)
from promo_bot.models import RunSummary
from promo_bot.notifiers.base import format_brl_currency


class DashboardTab(ctk.CTkFrame):
    """Main operational dashboard with hero artwork, KPI cards, deal cards, and console."""

    def __init__(self, master, app) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app
        self._build_ui()

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # 1. Hero brand + primary action bar
        hero = make_card(self, corner_radius=14)
        hero.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        hero.grid_columnconfigure(1, weight=1)

        if self.app.hero_logo is not None:
            ctk.CTkLabel(hero, text="", image=self.app.hero_logo).grid(
                row=0, column=0, rowspan=2, padx=(16, 14), pady=14
            )
        else:
            ctk.CTkLabel(hero, text="🤖", font=ui_font(40)).grid(
                row=0, column=0, rowspan=2, padx=(16, 14), pady=14
            )

        hero_top = ctk.CTkFrame(hero, fg_color="transparent")
        hero_top.grid(row=0, column=1, sticky="ew", padx=(0, 14), pady=(14, 4))
        hero_top.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            hero_top,
            text="Antigravity Deal Radar",
            font=ui_font(17, "bold"),
            text_color=TEXT_PRIMARY,
            anchor="w",
        ).grid(row=0, column=0, sticky="w")

        self.var_hero_sub = ctk.StringVar(value="")
        ctk.CTkLabel(
            hero_top,
            textvariable=self.var_hero_sub,
            font=ui_font(12),
            text_color=TEXT_MUTED,
            anchor="w",
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))
        self.refresh_hero_subtitle()

        actions = ctk.CTkFrame(hero, fg_color="transparent")
        actions.grid(row=1, column=1, sticky="ew", padx=(0, 14), pady=(4, 14))

        self.btn_run_live = ctk.CTkButton(
            actions,
            text="▶ Run Live Scan",
            height=34,
            corner_radius=8,
            font=ui_font(12, "bold"),
            fg_color=ACCENT_PRIMARY,
            hover_color=ACCENT_PRIMARY_HOVER,
            command=lambda: self.app.start_cycle(dry_run=False, use_fixture=False),
        )
        self.btn_run_live.pack(side="left", padx=(0, 6))

        self.btn_dry_run = ctk.CTkButton(
            actions,
            text="🧪 Dry-Run",
            height=34,
            corner_radius=8,
            font=ui_font(12, "bold"),
            fg_color=SUCCESS,
            hover_color=SUCCESS_HOVER,
            command=lambda: self.app.start_cycle(dry_run=True, use_fixture=False),
        )
        self.btn_dry_run.pack(side="left", padx=6)

        self.btn_fixture = ctk.CTkButton(
            actions,
            text="📦 Fixture",
            height=34,
            corner_radius=8,
            font=ui_font(12, "bold"),
            fg_color=ACCENT_VIOLET,
            hover_color=ACCENT_VIOLET_HOVER,
            command=lambda: self.app.start_cycle(dry_run=True, use_fixture=True),
        )
        self.btn_fixture.pack(side="left", padx=6)

        self.btn_test_tg = ctk.CTkButton(
            actions,
            text="📨 Test Alert",
            height=34,
            corner_radius=8,
            font=ui_font(12, "bold"),
            fg_color=ACCENT_AMBER,
            hover_color=ACCENT_AMBER_HOVER,
            command=self.app.send_test_telegram,
        )
        self.btn_test_tg.pack(side="left", padx=6)

        self.var_auto_monitor = ctk.BooleanVar(value=self.app.parameters.auto_run_in_gui)
        self.auto_switch = ctk.CTkSwitch(
            actions,
            text=f"Auto-Monitor ({self.app.parameters.search_interval_minutes}m)",
            variable=self.var_auto_monitor,
            font=ui_font(12, "bold"),
            progress_color=ACCENT_CYAN,
            command=self._toggle_auto_monitor,
        )
        self.auto_switch.pack(side="left", padx=(12, 6))

        self.btn_seed = ctk.CTkButton(
            actions,
            text="👁 Mark Seen",
            height=34,
            corner_radius=8,
            font=ui_font(12),
            fg_color=NEUTRAL_BTN,
            hover_color=NEUTRAL_BTN_HOVER,
            command=lambda: self.app.start_cycle(dry_run=False, seed_baseline=True),
        )
        self.btn_seed.pack(side="right", padx=(6, 0))

        self._action_buttons = [
            self.btn_run_live,
            self.btn_dry_run,
            self.btn_fixture,
            self.btn_test_tg,
            self.btn_seed,
        ]

        # 2. KPI Metric cards
        metrics = ctk.CTkFrame(self, fg_color="transparent")
        metrics.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        for col in range(6):
            metrics.grid_columnconfigure(col, weight=1)

        self._metric_vars: dict[str, ctk.StringVar] = {}
        cards = [
            ("sources_ok", "Sources OK", SUCCESS),
            ("sources_failed", "Errors", DANGER),
            ("collected", "Collected", ACCENT_CYAN),
            ("matched", "Eligible", ACCENT_VIOLET),
            ("duplicates", "Duplicates", NEUTRAL_BTN),
            ("sent", "Alerts Sent", ACCENT_AMBER),
        ]
        for idx, (key, label, stripe_color) in enumerate(cards):
            card = make_card(metrics, corner_radius=10)
            card.grid(row=0, column=idx, sticky="ew", padx=(0 if idx == 0 else 4, 0 if idx == 5 else 4))
            card.grid_columnconfigure(0, weight=1)

            ctk.CTkFrame(card, height=3, fg_color=stripe_color, corner_radius=2).grid(
                row=0, column=0, sticky="ew", padx=10, pady=(8, 2)
            )
            var = ctk.StringVar(value="-")
            self._metric_vars[key] = var
            ctk.CTkLabel(card, textvariable=var, font=ui_font(20, "bold"), text_color=TEXT_PRIMARY).grid(
                row=1, column=0, pady=(2, 0)
            )
            ctk.CTkLabel(card, text=label, font=ui_font(11), text_color=TEXT_MUTED).grid(
                row=2, column=0, pady=(0, 8)
            )

        # 3. Split workspace: Eligible Deals + Live Console
        workspace = ctk.CTkFrame(self, fg_color="transparent")
        workspace.grid(row=2, column=0, sticky="nsew")
        workspace.grid_columnconfigure(0, weight=1)
        workspace.grid_rowconfigure(0, weight=3)
        workspace.grid_rowconfigure(1, weight=2)

        deals_card = make_card(workspace, corner_radius=12)
        deals_card.grid(row=0, column=0, sticky="nsew", pady=(0, 8))
        deals_card.grid_columnconfigure(0, weight=1)
        deals_card.grid_rowconfigure(1, weight=1)

        deals_hdr = ctk.CTkFrame(deals_card, fg_color="transparent")
        deals_hdr.grid(row=0, column=0, sticky="ew", padx=14, pady=(10, 4))
        deals_hdr.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            deals_hdr,
            text="Eligible Deals from Last Scan",
            font=ui_font(14, "bold"),
            text_color=TEXT_PRIMARY,
        ).grid(row=0, column=0, sticky="w")
        self.var_deals_count = ctk.StringVar(value="Ready to scan")
        ctk.CTkLabel(
            deals_hdr,
            textvariable=self.var_deals_count,
            font=ui_font(11),
            text_color=TEXT_MUTED,
        ).grid(row=0, column=1, sticky="e")

        self.offers_scroll = ctk.CTkScrollableFrame(deals_card, fg_color="transparent")
        self.offers_scroll.grid(row=1, column=0, sticky="nsew", padx=8, pady=(0, 8))
        self.offers_scroll.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            self.offers_scroll,
            text="Click 'Dry-Run' to test live stores safely or 'Fixture' to preview offline sample deals.",
            font=ui_font(12),
            text_color=TEXT_MUTED,
        ).grid(row=0, column=0, sticky="w", padx=10, pady=14)

        log_card = make_card(workspace, corner_radius=12)
        log_card.grid(row=1, column=0, sticky="nsew")
        log_card.grid_columnconfigure(0, weight=1)
        log_card.grid_rowconfigure(1, weight=1)

        log_hdr = ctk.CTkFrame(log_card, fg_color="transparent")
        log_hdr.grid(row=0, column=0, sticky="ew", padx=14, pady=(8, 4))
        log_hdr.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            log_hdr,
            text="Live Execution Console",
            font=ui_font(13, "bold"),
            text_color=TEXT_PRIMARY,
        ).grid(row=0, column=0, sticky="w")
        ctk.CTkButton(
            log_hdr,
            text="Clear",
            width=64,
            height=24,
            corner_radius=6,
            font=ui_font(11),
            fg_color=BG_CARD_ALT,
            hover_color=BORDER,
            text_color=TEXT_MUTED,
            command=self._clear_log,
        ).grid(row=0, column=1, sticky="e")

        self.log_text = ctk.CTkTextbox(
            log_card,
            height=130,
            corner_radius=8,
            fg_color=BG_CONSOLE,
            text_color=TEXT_CONSOLE,
            font=ui_font(11, mono=True),
            state="disabled",
        )
        self.log_text.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))

    def _clear_log(self) -> None:
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    def _toggle_auto_monitor(self) -> None:
        self.app.set_auto_monitor(bool(self.var_auto_monitor.get()))

    def refresh_auto_monitor_label(self) -> None:
        self.auto_switch.configure(text=f"Auto-Monitor ({self.app.parameters.search_interval_minutes}m)")

    def refresh_hero_subtitle(self) -> None:
        src_on = sum(1 for s in self.app.config_data.sources if s.enabled)
        rules_on = sum(1 for r in self.app.config_data.rules if r.enabled)
        mins = self.app.parameters.search_interval_minutes
        self.var_hero_sub.set(
            f"{src_on} active sources  •  {rules_on} active rule(s)  •  Cloud & GUI interval: every {mins} min"
        )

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

        self.var_deals_count.set(f"{len(summary.matched_offers)} eligible")

        if not summary.matched_offers:
            ctk.CTkLabel(
                self.offers_scroll,
                text="No new eligible deals matched your active rules in this run.",
                font=ui_font(12),
                text_color=TEXT_MUTED,
            ).grid(row=0, column=0, sticky="w", padx=10, pady=14)
            return

        for idx, item in enumerate(summary.matched_offers):
            offer = item.offer
            card = make_card(self.offers_scroll, corner_radius=10, fg_color=BG_CARD_ALT)
            card.grid(row=idx, column=0, sticky="ew", padx=4, pady=4)
            card.grid_columnconfigure(0, weight=1)

            ctk.CTkLabel(
                card,
                text=offer.title,
                font=ui_font(13, "bold"),
                text_color=TEXT_PRIMARY,
                anchor="w",
                justify="left",
                wraplength=640,
            ).grid(row=0, column=0, sticky="w", padx=12, pady=(8, 4))

            meta = ctk.CTkFrame(card, fg_color="transparent")
            meta.grid(row=1, column=0, sticky="w", padx=12, pady=(0, 8))

            ctk.CTkLabel(
                meta,
                text=format_brl_currency(offer.price),
                font=ui_font(14, "bold"),
                text_color=SUCCESS,
            ).pack(side="left", padx=(0, 8))

            if offer.reference_price and offer.price and offer.reference_price > offer.price:
                ctk.CTkLabel(
                    meta,
                    text=f"from {format_brl_currency(offer.reference_price)}",
                    font=ui_font(11),
                    text_color=TEXT_MUTED,
                ).pack(side="left", padx=(0, 8))

            if offer.discount_percent:
                make_pill(meta, f"-{offer.discount_percent:g}%", fg_color=ACCENT_AMBER, text_color="#FFFFFF").pack(
                    side="left", padx=(0, 6)
                )
            if item.is_price_drop:
                make_pill(meta, "PRICE DROP", fg_color=DANGER, text_color="#FFFFFF").pack(side="left", padx=(0, 6))

            make_pill(meta, offer.store or offer.source_name, fg_color=BORDER, text_color=TEXT_PRIMARY).pack(
                side="left", padx=(0, 6)
            )
            if offer.coupon:
                make_pill(meta, f"Coupon: {offer.coupon}", fg_color=ACCENT_VIOLET, text_color="#FFFFFF").pack(
                    side="left", padx=(0, 6)
                )
            make_pill(meta, ", ".join(item.matched_rules), fg_color=ACCENT_PRIMARY, text_color="#FFFFFF").pack(
                side="left"
            )

            ctk.CTkButton(
                card,
                text="Open Deal ↗",
                width=110,
                height=32,
                corner_radius=8,
                font=ui_font(12, "bold"),
                fg_color=ACCENT_PRIMARY,
                hover_color=ACCENT_PRIMARY_HOVER,
                command=lambda u=offer.url: webbrowser.open(u),
            ).grid(row=0, column=1, rowspan=2, padx=12, pady=10)
