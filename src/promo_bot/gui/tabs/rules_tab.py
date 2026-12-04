"""Rules view: master-detail editor with inline quick-enable toggles."""

from __future__ import annotations

from tkinter import messagebox
import customtkinter as ctk

from promo_bot.gui.helpers import parse_csv_keywords, parse_optional_float_entry, slugify_rule_id
from promo_bot.gui.theme import (
    ACCENT_PRIMARY,
    ACCENT_PRIMARY_HOVER,
    BG_CARD_ALT,
    BORDER,
    DANGER,
    DANGER_HOVER,
    NEUTRAL_BTN,
    NEUTRAL_BTN_HOVER,
    SIDEBAR_ACTIVE_BG,
    SUCCESS,
    SUCCESS_HOVER,
    TEXT_MUTED,
    TEXT_PRIMARY,
    make_card,
    ui_font,
)
from promo_bot.models import FilterRule


class RulesTab(ctk.CTkFrame):
    """Visual master-detail editor for product filtering rules."""

    def __init__(self, master, app) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app
        self._selected_index: int | None = None
        self._build_ui()
        self.refresh_list()

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=2)
        self.grid_columnconfigure(1, weight=3)
        self.grid_rowconfigure(0, weight=1)

        # Left panel: master rule list with inline switches
        left = make_card(self, corner_radius=12)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(2, weight=1)

        ctk.CTkLabel(left, text="Filtering Rules", font=ui_font(14, "bold"), text_color=TEXT_PRIMARY).grid(
            row=0, column=0, sticky="w", padx=12, pady=(12, 6)
        )

        self.search_var = ctk.StringVar()
        self.search_var.trace_add("write", lambda *_: self.refresh_list())
        ctk.CTkEntry(
            left,
            textvariable=self.search_var,
            placeholder_text="Search by name or category...",
            height=34,
        ).grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 6))

        self.list_scroll = ctk.CTkScrollableFrame(left, fg_color="transparent")
        self.list_scroll.grid(row=2, column=0, sticky="nsew", padx=6, pady=4)
        self.list_scroll.grid_columnconfigure(0, weight=1)

        btn_bar = ctk.CTkFrame(left, fg_color="transparent")
        btn_bar.grid(row=3, column=0, sticky="ew", padx=10, pady=10)
        ctk.CTkButton(
            btn_bar,
            text="+ New Rule",
            width=100,
            height=32,
            corner_radius=8,
            font=ui_font(12, "bold"),
            fg_color=ACCENT_PRIMARY,
            hover_color=ACCENT_PRIMARY_HOVER,
            command=self._new_rule,
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            btn_bar,
            text="Duplicate",
            width=82,
            height=32,
            corner_radius=8,
            font=ui_font(12),
            fg_color=NEUTRAL_BTN,
            hover_color=NEUTRAL_BTN_HOVER,
            command=self._duplicate_rule,
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            btn_bar,
            text="Delete",
            width=74,
            height=32,
            corner_radius=8,
            font=ui_font(12),
            fg_color=DANGER,
            hover_color=DANGER_HOVER,
            command=self._delete_rule,
        ).pack(side="right")

        # Right panel: grouped editor cards
        right = ctk.CTkScrollableFrame(self, fg_color="transparent")
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_columnconfigure(0, weight=1)

        self.var_enabled = ctk.BooleanVar(value=True)
        self.var_name = ctk.StringVar()
        self.var_id = ctk.StringVar()
        self.var_category = ctk.StringVar()
        self.var_sources = ctk.StringVar()
        self.var_any_kw = ctk.StringVar()
        self.var_all_kw = ctk.StringVar()
        self.var_excl_kw = ctk.StringVar()
        self.var_min_price = ctk.StringVar()
        self.var_max_price = ctk.StringVar()
        self.var_min_disc = ctk.StringVar()
        self.var_require_price = ctk.BooleanVar(value=True)

        # Card 1: Identity
        c1 = make_card(right, corner_radius=12)
        c1.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        c1.grid_columnconfigure(1, weight=1)

        hdr1 = ctk.CTkFrame(c1, fg_color="transparent")
        hdr1.grid(row=0, column=0, columnspan=2, sticky="ew", padx=12, pady=(10, 6))
        hdr1.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(hdr1, text="1. Rule Identity", font=ui_font(14, "bold"), text_color=TEXT_PRIMARY).grid(
            row=0, column=0, sticky="w"
        )
        ctk.CTkSwitch(
            hdr1,
            text="Enabled",
            variable=self.var_enabled,
            font=ui_font(12, "bold"),
            progress_color=SUCCESS,
        ).grid(row=0, column=1, sticky="e")

        for r, (lbl, var, ph) in enumerate(
            [
                ("Rule name", self.var_name, "e.g. NVIDIA RTX GPUs"),
                ("Unique ID", self.var_id, "e.g. gpu_rtx"),
                ("Category", self.var_category, "e.g. PC Gaming Hardware or Other Products"),
                ("Limit to sources (optional)", self.var_sources, "Comma-separated source names; empty = all active"),
            ],
            start=1,
        ):
            ctk.CTkLabel(c1, text=lbl, font=ui_font(12), text_color=TEXT_MUTED).grid(
                row=r, column=0, sticky="w", padx=12, pady=5
            )
            ctk.CTkEntry(c1, textvariable=var, placeholder_text=ph, height=32).grid(
                row=r, column=1, sticky="ew", padx=12, pady=5
            )
        ctk.CTkFrame(c1, height=4, fg_color="transparent").grid(row=5, column=0)

        # Card 2: Keywords
        c2 = make_card(right, corner_radius=12)
        c2.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        c2.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(c2, text="2. Keyword Matching (Case & Accent Insensitive)", font=ui_font(14, "bold"), text_color=TEXT_PRIMARY).grid(
            row=0, column=0, columnspan=2, sticky="w", padx=12, pady=(10, 6)
        )
        for r, (lbl, var, ph) in enumerate(
            [
                ("Match ANY of (CSV)", self.var_any_kw, "e.g. rtx 5060, rtx 5060 ti, rtx 5070"),
                ("Require ALL of (CSV)", self.var_all_kw, "Optional: every word here must appear in title"),
                ("Exclude terms (CSV)", self.var_excl_kw, "e.g. notebook, laptop, cabo, suporte"),
            ],
            start=1,
        ):
            ctk.CTkLabel(c2, text=lbl, font=ui_font(12), text_color=TEXT_MUTED).grid(
                row=r, column=0, sticky="w", padx=12, pady=5
            )
            ctk.CTkEntry(c2, textvariable=var, placeholder_text=ph, height=32).grid(
                row=r, column=1, sticky="ew", padx=12, pady=5
            )
        ctk.CTkFrame(c2, height=4, fg_color="transparent").grid(row=4, column=0)

        # Card 3: Price & Discount
        c3 = make_card(right, corner_radius=12)
        c3.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        for col in range(3):
            c3.grid_columnconfigure(col, weight=1)

        ctk.CTkLabel(c3, text="3. Price & Discount Bounds", font=ui_font(14, "bold"), text_color=TEXT_PRIMARY).grid(
            row=0, column=0, columnspan=3, sticky="w", padx=12, pady=(10, 6)
        )
        for col, (lbl, var, ph) in enumerate(
            [
                ("Min Price (R$)", self.var_min_price, "Optional"),
                ("Max Price (R$)", self.var_max_price, "e.g. 3000"),
                ("Min Discount (%)", self.var_min_disc, "Optional"),
            ]
        ):
            ctk.CTkLabel(c3, text=lbl, font=ui_font(11), text_color=TEXT_MUTED).grid(
                row=1, column=col, sticky="w", padx=12, pady=(2, 2)
            )
            ctk.CTkEntry(c3, textvariable=var, placeholder_text=ph, height=32).grid(
                row=2, column=col, sticky="ew", padx=12, pady=(0, 8)
            )

        ctk.CTkCheckBox(
            c3,
            text="Require known price whenever min/max price bounds are configured",
            variable=self.var_require_price,
            font=ui_font(12),
        ).grid(row=3, column=0, columnspan=3, sticky="w", padx=12, pady=(2, 12))

        ctk.CTkButton(
            right,
            text="💾 Save Rule Changes",
            height=38,
            corner_radius=10,
            font=ui_font(13, "bold"),
            fg_color=SUCCESS,
            hover_color=SUCCESS_HOVER,
            command=self._save_current_rule,
        ).grid(row=3, column=0, sticky="ew", pady=(2, 8))

        if self.app.config_data.rules:
            self._select_rule(0)

    def refresh_list(self) -> None:
        for child in self.list_scroll.winfo_children():
            child.destroy()

        query = self.search_var.get().strip().lower()
        for idx, rule in enumerate(self.app.config_data.rules):
            if query and query not in rule.name.lower() and query not in rule.category.lower():
                continue
            is_selected = idx == self._selected_index
            card = make_card(
                self.list_scroll,
                corner_radius=10,
                fg_color=SIDEBAR_ACTIVE_BG if is_selected else BG_CARD_ALT,
            )
            card.grid(row=idx, column=0, sticky="ew", padx=2, pady=3)
            card.grid_columnconfigure(0, weight=1)

            price_txt = f"≤ R$ {rule.max_price:g}" if rule.max_price else "no cap"
            btn = ctk.CTkButton(
                card,
                text=f"{rule.name}\n{rule.category} • {price_txt}",
                anchor="w",
                fg_color="transparent",
                hover_color=SIDEBAR_ACTIVE_BG,
                text_color=TEXT_PRIMARY,
                font=ui_font(12, "bold" if is_selected else "normal"),
                command=lambda i=idx: self._select_rule(i),
            )
            btn.grid(row=0, column=0, sticky="ew", padx=(6, 2), pady=4)

            sw_var = ctk.BooleanVar(value=rule.enabled)
            sw = ctk.CTkSwitch(
                card,
                text="",
                width=40,
                variable=sw_var,
                progress_color=SUCCESS,
                command=lambda i=idx, v=sw_var: self._quick_toggle(i, v),
            )
            sw.grid(row=0, column=1, padx=(2, 8), pady=4)

    def _quick_toggle(self, idx: int, var: ctk.BooleanVar) -> None:
        rules = self.app.config_data.rules
        if not (0 <= idx < len(rules)):
            return
        rules[idx].enabled = bool(var.get())
        if idx == self._selected_index:
            self.var_enabled.set(rules[idx].enabled)
        self.app.persist_config()
        state_str = "enabled" if rules[idx].enabled else "paused"
        self.app.show_toast(f"Rule '{rules[idx].name}' {state_str}.", kind="info")

    def _select_rule(self, idx: int) -> None:
        rules = self.app.config_data.rules
        if not (0 <= idx < len(rules)):
            return
        self._selected_index = idx
        rule = rules[idx]
        self.var_enabled.set(rule.enabled)
        self.var_name.set(rule.name)
        self.var_id.set(rule.id)
        self.var_category.set(rule.category)
        self.var_sources.set(", ".join(rule.sources))
        self.var_any_kw.set(", ".join(rule.any_keywords))
        self.var_all_kw.set(", ".join(rule.all_keywords))
        self.var_excl_kw.set(", ".join(rule.exclude_keywords))
        self.var_min_price.set("" if rule.min_price is None else str(rule.min_price))
        self.var_max_price.set("" if rule.max_price is None else str(rule.max_price))
        self.var_min_disc.set("" if rule.min_discount_percent is None else str(rule.min_discount_percent))
        self.var_require_price.set(rule.require_price)
        self.refresh_list()

    def _new_rule(self) -> None:
        existing_ids = {r.id for r in self.app.config_data.rules}
        idx = len(self.app.config_data.rules) + 1
        new_id = f"rule_{idx}"
        while new_id in existing_ids:
            idx += 1
            new_id = f"rule_{idx}"

        new_rule = FilterRule(
            id=new_id,
            name="New Rule",
            category="Other Products",
            enabled=True,
            any_keywords=["keyword"],
            max_price=500.0,
        )
        self.app.config_data.rules.append(new_rule)
        self.app.persist_config()
        self._select_rule(len(self.app.config_data.rules) - 1)
        self.app.show_toast("Created new rule.", kind="info")

    def _duplicate_rule(self) -> None:
        if self._selected_index is None:
            return
        src = self.app.config_data.rules[self._selected_index]
        existing_ids = {r.id for r in self.app.config_data.rules}
        new_id = f"{src.id}_copy"
        n = 2
        while new_id in existing_ids:
            new_id = f"{src.id}_copy_{n}"
            n += 1
        copy_rule = FilterRule(
            id=new_id,
            name=f"{src.name} (Copy)",
            category=src.category,
            enabled=src.enabled,
            sources=list(src.sources),
            any_keywords=list(src.any_keywords),
            all_keywords=list(src.all_keywords),
            exclude_keywords=list(src.exclude_keywords),
            min_price=src.min_price,
            max_price=src.max_price,
            min_discount_percent=src.min_discount_percent,
            require_price=src.require_price,
        )
        self.app.config_data.rules.append(copy_rule)
        self.app.persist_config()
        self._select_rule(len(self.app.config_data.rules) - 1)
        self.app.show_toast(f"Duplicated '{src.name}'.", kind="info")

    def _delete_rule(self) -> None:
        if self._selected_index is None:
            return
        rule = self.app.config_data.rules[self._selected_index]
        if not messagebox.askyesno("Delete Rule", f"Delete rule '{rule.name}'?"):
            return
        del self.app.config_data.rules[self._selected_index]
        self._selected_index = 0 if self.app.config_data.rules else None
        self.app.persist_config()
        if self._selected_index is not None:
            self._select_rule(self._selected_index)
        else:
            self.refresh_list()
        self.app.show_toast(f"Deleted rule '{rule.name}'.", kind="info")

    def _save_current_rule(self) -> None:
        if self._selected_index is None:
            return
        name = self.var_name.get().strip()
        if not name:
            messagebox.showwarning("Validation Error", "Please enter a rule name.")
            return

        rule_id = self.var_id.get().strip() or slugify_rule_id(name)
        for idx, other in enumerate(self.app.config_data.rules):
            if idx != self._selected_index and other.id == rule_id:
                messagebox.showwarning("Validation Error", f"Another rule already uses ID '{rule_id}'.")
                return

        try:
            min_p = parse_optional_float_entry(self.var_min_price.get())
            max_p = parse_optional_float_entry(self.var_max_price.get())
            min_d = parse_optional_float_entry(self.var_min_disc.get())
        except ValueError:
            messagebox.showwarning("Validation Error", "Prices and minimum discount must be numeric.")
            return

        self.app.config_data.rules[self._selected_index] = FilterRule(
            id=rule_id,
            name=name,
            category=self.var_category.get().strip() or "General",
            enabled=bool(self.var_enabled.get()),
            sources=parse_csv_keywords(self.var_sources.get()),
            any_keywords=parse_csv_keywords(self.var_any_kw.get()),
            all_keywords=parse_csv_keywords(self.var_all_kw.get()),
            exclude_keywords=parse_csv_keywords(self.var_excl_kw.get()),
            min_price=min_p,
            max_price=max_p,
            min_discount_percent=min_d,
            require_price=bool(self.var_require_price.get()),
        )
        self.app.persist_config()
        self.refresh_list()
        self.app.show_toast(f"Saved rule '{name}' to config/targets.yaml.", kind="success")
