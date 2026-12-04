"""History view: search, open, forget, and sync notified deal records."""

from __future__ import annotations

from tkinter import messagebox
import webbrowser
import customtkinter as ctk

from promo_bot.gui.theme import (
    ACCENT_PRIMARY,
    ACCENT_PRIMARY_HOVER,
    BG_CARD_ALT,
    BORDER,
    DANGER,
    DANGER_HOVER,
    NEUTRAL_BTN,
    NEUTRAL_BTN_HOVER,
    SUCCESS,
    TEXT_MUTED,
    TEXT_PRIMARY,
    make_card,
    make_pill,
    ui_font,
)
from promo_bot.notifiers.base import format_brl_currency
from promo_bot.state import SeenOffersStore


class HistoryTab(ctk.CTkFrame):
    """Viewer and manager for data/seen_offers.json."""

    def __init__(self, master, app) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app
        self._build_ui()
        self.refresh_history()

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        top = make_card(self, corner_radius=12)
        top.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        top.grid_columnconfigure(0, weight=1)

        bar = ctk.CTkFrame(top, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew", padx=12, pady=10)
        bar.grid_columnconfigure(0, weight=1)

        self.search_var = ctk.StringVar()
        self.search_var.trace_add("write", lambda *_: self.refresh_history())
        ctk.CTkEntry(
            bar,
            textvariable=self.search_var,
            placeholder_text="Search by product title, store, or offer ID...",
            height=34,
        ).grid(row=0, column=0, sticky="ew", padx=(0, 10))

        self.var_count = ctk.StringVar(value="0 items")
        ctk.CTkLabel(bar, textvariable=self.var_count, font=ui_font(12, "bold"), text_color=TEXT_MUTED).grid(
            row=0, column=1, padx=(0, 10)
        )

        ctk.CTkButton(
            bar,
            text="🔄 Reload",
            width=96,
            height=32,
            corner_radius=8,
            font=ui_font(12),
            fg_color=NEUTRAL_BTN,
            hover_color=NEUTRAL_BTN_HOVER,
            command=self.refresh_history,
        ).grid(row=0, column=2, padx=(0, 6))

        ctk.CTkButton(
            bar,
            text="☁ Pull Cloud History",
            width=150,
            height=32,
            corner_radius=8,
            font=ui_font(12, "bold"),
            fg_color=ACCENT_PRIMARY,
            hover_color=ACCENT_PRIMARY_HOVER,
            command=self.app.sync_pull_state,
        ).grid(row=0, column=3, padx=(0, 6))

        ctk.CTkButton(
            bar,
            text="🗑 Clear All",
            width=96,
            height=32,
            corner_radius=8,
            font=ui_font(12),
            fg_color=DANGER,
            hover_color=DANGER_HOVER,
            command=self._clear_all,
        ).grid(row=0, column=4)

        list_card = make_card(self, corner_radius=12)
        list_card.grid(row=1, column=0, sticky="nsew")
        list_card.grid_columnconfigure(0, weight=1)
        list_card.grid_rowconfigure(0, weight=1)

        self.items_scroll = ctk.CTkScrollableFrame(list_card, fg_color="transparent")
        self.items_scroll.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)
        self.items_scroll.grid_columnconfigure(0, weight=1)

    def refresh_history(self) -> None:
        for child in self.items_scroll.winfo_children():
            child.destroy()

        store = SeenOffersStore(self.app.state_path)
        store.load()
        items = store.list_items()
        q = self.search_var.get().strip().lower()
        if q:
            items = [
                it
                for it in items
                if q in str(it.get("title", "")).lower()
                or q in str(it.get("offer_id", "")).lower()
                or q in str(it.get("store", "")).lower()
            ]

        self.var_count.set(f"{len(items)} deal(s)")

        if not items:
            ctk.CTkLabel(
                self.items_scroll,
                text="No notified deals recorded in history yet.",
                font=ui_font(12),
                text_color=TEXT_MUTED,
            ).grid(row=0, column=0, sticky="w", padx=12, pady=16)
            return

        for idx, item in enumerate(items[:150]):
            card = make_card(self.items_scroll, corner_radius=10, fg_color=BG_CARD_ALT)
            card.grid(row=idx, column=0, sticky="ew", padx=4, pady=4)
            card.grid_columnconfigure(0, weight=1)

            title = item.get("title") or item.get("offer_id")
            ctk.CTkLabel(
                card,
                text=title,
                font=ui_font(13, "bold"),
                text_color=TEXT_PRIMARY,
                anchor="w",
                justify="left",
                wraplength=620,
            ).grid(row=0, column=0, sticky="w", padx=12, pady=(8, 4))

            meta = ctk.CTkFrame(card, fg_color="transparent")
            meta.grid(row=1, column=0, sticky="w", padx=12, pady=(0, 8))

            ctk.CTkLabel(
                meta,
                text=format_brl_currency(item.get("last_price")),
                font=ui_font(13, "bold"),
                text_color=SUCCESS,
            ).pack(side="left", padx=(0, 8))

            make_pill(
                meta,
                item.get("store") or item.get("source_name") or "Unknown",
                fg_color=BORDER,
                text_color=TEXT_PRIMARY,
            ).pack(side="left", padx=(0, 6))

            notified_at = str(item.get("last_notified_at") or "")[:19].replace("T", " ")
            if notified_at:
                ctk.CTkLabel(
                    meta,
                    text=f"{notified_at} UTC",
                    font=ui_font(11),
                    text_color=TEXT_MUTED,
                ).pack(side="left", padx=(0, 8))

            rules = ", ".join(item.get("rules") or [])
            if rules:
                make_pill(meta, rules, fg_color=ACCENT_PRIMARY, text_color="#FFFFFF").pack(side="left")

            btns = ctk.CTkFrame(card, fg_color="transparent")
            btns.grid(row=0, column=1, rowspan=2, padx=10, pady=8)

            url = item.get("url") or ""
            if url:
                ctk.CTkButton(
                    btns,
                    text="Open ↗",
                    width=78,
                    height=30,
                    corner_radius=8,
                    font=ui_font(12, "bold"),
                    fg_color=ACCENT_PRIMARY,
                    hover_color=ACCENT_PRIMARY_HOVER,
                    command=lambda u=url: webbrowser.open(u),
                ).pack(side="left", padx=(0, 6))
            ctk.CTkButton(
                btns,
                text="Forget",
                width=76,
                height=30,
                corner_radius=8,
                font=ui_font(12),
                fg_color=NEUTRAL_BTN,
                hover_color=NEUTRAL_BTN_HOVER,
                command=lambda oid=item["offer_id"]: self._remove_item(oid),
            ).pack(side="left")

    def _remove_item(self, offer_id: str) -> None:
        store = SeenOffersStore(self.app.state_path)
        store.load()
        if store.remove(offer_id):
            store.save()
        self.refresh_history()
        self.app.show_toast("Removed item from history (eligible for re-alert).", kind="info")

    def _clear_all(self) -> None:
        if not messagebox.askyesno("Clear History", "Delete all notified deal records from local history?"):
            return
        store = SeenOffersStore(self.app.state_path)
        store.load()
        store.clear()
        store.save()
        self.refresh_history()
        self.app.show_toast("Local alert history cleared.", kind="info")
