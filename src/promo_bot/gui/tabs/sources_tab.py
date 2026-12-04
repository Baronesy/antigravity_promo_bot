"""Sources view: search/filter sources, toggle active state, smart fields, and live test."""

from __future__ import annotations

import json
from tkinter import messagebox
import customtkinter as ctk

from promo_bot.collectors.registry import SUPPORTED_SOURCE_TYPES
from promo_bot.gui.theme import (
    ACCENT_PRIMARY,
    ACCENT_PRIMARY_HOVER,
    BG_CARD_ALT,
    BG_CONSOLE,
    DANGER,
    DANGER_HOVER,
    SIDEBAR_ACTIVE_BG,
    SOURCE_TYPE_COLORS,
    SUCCESS,
    SUCCESS_HOVER,
    TEXT_CONSOLE,
    TEXT_MUTED,
    TEXT_PRIMARY,
    make_card,
    make_pill,
    ui_font,
)
from promo_bot.models import SourceConfig


class SourcesTab(ctk.CTkFrame):
    """Master-detail deal source manager with smart type-specific fields and Advanced JSON."""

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

        # Left master list
        left = make_card(self, corner_radius=12)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(3, weight=1)

        ctk.CTkLabel(left, text="Deal Sources", font=ui_font(14, "bold"), text_color=TEXT_PRIMARY).grid(
            row=0, column=0, sticky="w", padx=12, pady=(12, 6)
        )

        self.search_var = ctk.StringVar()
        self.search_var.trace_add("write", lambda *_: self.refresh_list())
        ctk.CTkEntry(left, textvariable=self.search_var, placeholder_text="Search sources...", height=34).grid(
            row=1, column=0, sticky="ew", padx=10, pady=(0, 6)
        )

        self.filter_seg = ctk.CTkSegmentedButton(
            left,
            values=["All", "Active", "Paused"],
            command=lambda *_: self.refresh_list(),
            font=ui_font(11, "bold"),
            height=28,
        )
        self.filter_seg.set("All")
        self.filter_seg.grid(row=2, column=0, sticky="ew", padx=10, pady=(0, 6))

        self.list_scroll = ctk.CTkScrollableFrame(left, fg_color="transparent")
        self.list_scroll.grid(row=3, column=0, sticky="nsew", padx=6, pady=4)
        self.list_scroll.grid_columnconfigure(0, weight=1)

        btns = ctk.CTkFrame(left, fg_color="transparent")
        btns.grid(row=4, column=0, sticky="ew", padx=10, pady=10)
        ctk.CTkButton(
            btns,
            text="+ New Source",
            width=110,
            height=32,
            corner_radius=8,
            font=ui_font(12, "bold"),
            fg_color=ACCENT_PRIMARY,
            hover_color=ACCENT_PRIMARY_HOVER,
            command=self._new_source,
        ).pack(side="left")
        ctk.CTkButton(
            btns,
            text="Delete",
            width=80,
            height=32,
            corner_radius=8,
            font=ui_font(12),
            fg_color=DANGER,
            hover_color=DANGER_HOVER,
            command=self._delete_source,
        ).pack(side="right")

        # Right detail editor + test console
        right = ctk.CTkScrollableFrame(self, fg_color="transparent")
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_columnconfigure(0, weight=1)

        cfg_card = make_card(right, corner_radius=12)
        cfg_card.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        cfg_card.grid_columnconfigure(1, weight=1)

        hdr = ctk.CTkFrame(cfg_card, fg_color="transparent")
        hdr.grid(row=0, column=0, columnspan=2, sticky="ew", padx=12, pady=(10, 6))
        hdr.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(hdr, text="Source Configuration", font=ui_font(14, "bold"), text_color=TEXT_PRIMARY).grid(
            row=0, column=0, sticky="w"
        )
        self.var_enabled = ctk.BooleanVar(value=True)
        ctk.CTkSwitch(
            hdr,
            text="Enabled",
            variable=self.var_enabled,
            font=ui_font(12, "bold"),
            progress_color=SUCCESS,
        ).grid(row=0, column=1, sticky="e")

        self.var_name = ctk.StringVar()
        ctk.CTkLabel(cfg_card, text="Unique name", font=ui_font(12), text_color=TEXT_MUTED).grid(
            row=1, column=0, sticky="w", padx=12, pady=4
        )
        ctk.CTkEntry(cfg_card, textvariable=self.var_name, height=32).grid(
            row=1, column=1, sticky="ew", padx=12, pady=4
        )

        self.var_type = ctk.StringVar(value="promobit")
        ctk.CTkLabel(cfg_card, text="Collector type", font=ui_font(12), text_color=TEXT_MUTED).grid(
            row=2, column=0, sticky="w", padx=12, pady=4
        )
        ctk.CTkOptionMenu(
            cfg_card,
            variable=self.var_type,
            values=list(SUPPORTED_SOURCE_TYPES),
            command=lambda *_: self._render_smart_fields({}),
            height=32,
        ).grid(row=2, column=1, sticky="w", padx=12, pady=4)

        # Smart type-specific fields container
        self.smart_frame = ctk.CTkFrame(cfg_card, fg_color=BG_CARD_ALT, corner_radius=8)
        self.smart_frame.grid(row=3, column=0, columnspan=2, sticky="ew", padx=12, pady=8)
        self.smart_frame.grid_columnconfigure(1, weight=1)
        self._smart_vars: dict[str, ctk.StringVar] = {}

        # Advanced JSON block
        ctk.CTkLabel(cfg_card, text="Advanced Parameters (JSON)", font=ui_font(12), text_color=TEXT_MUTED).grid(
            row=4, column=0, sticky="nw", padx=12, pady=(6, 4)
        )
        self.params_box = ctk.CTkTextbox(cfg_card, height=110, font=ui_font(11, mono=True))
        self.params_box.grid(row=4, column=1, sticky="ew", padx=12, pady=(6, 8))

        actions = ctk.CTkFrame(cfg_card, fg_color="transparent")
        actions.grid(row=5, column=0, columnspan=2, sticky="ew", padx=12, pady=(4, 12))
        ctk.CTkButton(
            actions,
            text="💾 Save Source",
            height=34,
            corner_radius=8,
            font=ui_font(12, "bold"),
            fg_color=SUCCESS,
            hover_color=SUCCESS_HOVER,
            command=self._save_current_source,
        ).pack(side="left", padx=(0, 8))
        self.btn_test = ctk.CTkButton(
            actions,
            text="🔍 Test Source Live",
            height=34,
            corner_radius=8,
            font=ui_font(12, "bold"),
            fg_color=ACCENT_PRIMARY,
            hover_color=ACCENT_PRIMARY_HOVER,
            command=self._test_selected_source,
        )
        self.btn_test.pack(side="left")

        # Test output card
        test_card = make_card(right, corner_radius=12)
        test_card.grid(row=1, column=0, sticky="ew")
        test_card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(test_card, text="Live Test Preview", font=ui_font(13, "bold"), text_color=TEXT_PRIMARY).grid(
            row=0, column=0, sticky="w", padx=12, pady=(10, 4)
        )
        self.test_output = ctk.CTkTextbox(
            test_card,
            height=150,
            corner_radius=8,
            fg_color=BG_CONSOLE,
            text_color=TEXT_CONSOLE,
            font=ui_font(11, mono=True),
            state="disabled",
        )
        self.test_output.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 10))

        if self.app.config_data.sources:
            self._select_source(0)

    def _render_smart_fields(self, params: dict) -> None:
        for child in self.smart_frame.winfo_children():
            child.destroy()
        self._smart_vars.clear()

        src_type = self.var_type.get().strip().lower()
        specs: list[tuple[str, str, str]] = []
        if src_type == "telegram_channel":
            specs = [
                ("channel", "Channel username", "e.g. guigapromos"),
                ("store", "Fixed store label (opt.)", "e.g. Pichau or Terabyte"),
            ]
        elif src_type == "kabum":
            specs = [
                ("mode", "Mode (category / search)", "category"),
                ("category", "Category slug", "e.g. hardware/placa-de-video-vga"),
                ("query", "Search query (if search)", "e.g. placa de video rtx"),
                ("page_size", "Page size", "40"),
                ("sort", "Sort order", "most_searched"),
            ]
        elif src_type == "pelando":
            specs = [
                ("mode", "Mode (recent / search)", "recent"),
                ("query", "Search query (if search)", "e.g. ryzen"),
            ]
        elif src_type in ("promobit", "meupc", "rss"):
            specs = [("url", "Feed / Page URL", "https://...")]
        elif src_type == "fixture":
            specs = [("path", "Local JSON path", "fixtures/sample_offers.json")]
        elif src_type in ("html", "json"):
            specs = [("url", "Endpoint / Page URL", "https://...")]

        if not specs:
            return

        ctk.CTkLabel(
            self.smart_frame,
            text="Quick Fields (auto-synced to JSON below)",
            font=ui_font(11, "bold"),
            text_color=TEXT_MUTED,
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=10, pady=(8, 4))

        for r, (key, label, ph) in enumerate(specs, start=1):
            val = params.get(key, "")
            var = ctk.StringVar(value="" if val is None else str(val))
            self._smart_vars[key] = var
            var.trace_add("write", lambda *_args, k=key, v=var: self._sync_smart_field_to_json(k, v))
            ctk.CTkLabel(self.smart_frame, text=label, font=ui_font(11), text_color=TEXT_MUTED).grid(
                row=r, column=0, sticky="w", padx=10, pady=3
            )
            ctk.CTkEntry(self.smart_frame, textvariable=var, placeholder_text=ph, height=28).grid(
                row=r, column=1, sticky="ew", padx=10, pady=3
            )
        ctk.CTkFrame(self.smart_frame, height=4, fg_color="transparent").grid(row=len(specs) + 1, column=0)

    def _sync_smart_field_to_json(self, key: str, var: ctk.StringVar) -> None:
        try:
            raw = self.params_box.get("1.0", "end").strip() or "{}"
            current = json.loads(raw)
            if not isinstance(current, dict):
                return
        except Exception:
            return

        val_str = var.get().strip()
        if not val_str:
            current.pop(key, None)
        elif key == "page_size" and val_str.isdigit():
            current[key] = int(val_str)
        else:
            current[key] = val_str

        self.params_box.delete("1.0", "end")
        self.params_box.insert("1.0", json.dumps(current, ensure_ascii=False, indent=2))

    def refresh_list(self) -> None:
        for child in self.list_scroll.winfo_children():
            child.destroy()

        query = self.search_var.get().strip().lower()
        mode = self.filter_seg.get()
        for idx, src in enumerate(self.app.config_data.sources):
            if query and query not in src.name.lower() and query not in src.type.lower():
                continue
            if mode == "Active" and not src.enabled:
                continue
            if mode == "Paused" and src.enabled:
                continue

            is_selected = idx == self._selected_index
            card = make_card(
                self.list_scroll,
                corner_radius=10,
                fg_color=SIDEBAR_ACTIVE_BG if is_selected else BG_CARD_ALT,
            )
            card.grid(row=idx, column=0, sticky="ew", padx=2, pady=3)
            card.grid_columnconfigure(1, weight=1)

            badge_color = SOURCE_TYPE_COLORS.get(src.type, ("#475569", "#475569"))
            make_pill(card, src.type, fg_color=badge_color, text_color="#FFFFFF", font_size=10).grid(
                row=0, column=0, padx=(8, 4), pady=6
            )

            btn = ctk.CTkButton(
                card,
                text=src.name,
                anchor="w",
                fg_color="transparent",
                hover_color=SIDEBAR_ACTIVE_BG,
                text_color=TEXT_PRIMARY,
                font=ui_font(12, "bold" if is_selected else "normal"),
                command=lambda i=idx: self._select_source(i),
            )
            btn.grid(row=0, column=1, sticky="ew", padx=2, pady=4)

            sw_var = ctk.BooleanVar(value=src.enabled)
            ctk.CTkSwitch(
                card,
                text="",
                width=40,
                variable=sw_var,
                progress_color=SUCCESS,
                command=lambda i=idx, v=sw_var: self._quick_toggle(i, v),
            ).grid(row=0, column=2, padx=(2, 8), pady=4)

    def _quick_toggle(self, idx: int, var: ctk.BooleanVar) -> None:
        sources = self.app.config_data.sources
        if not (0 <= idx < len(sources)):
            return
        sources[idx].enabled = bool(var.get())
        if idx == self._selected_index:
            self.var_enabled.set(sources[idx].enabled)
        self.app.persist_config()
        state_str = "enabled" if sources[idx].enabled else "paused"
        self.app.show_toast(f"Source '{sources[idx].name}' {state_str}.", kind="info")

    def _select_source(self, idx: int) -> None:
        sources = self.app.config_data.sources
        if not (0 <= idx < len(sources)):
            return
        self._selected_index = idx
        src = sources[idx]
        self.var_enabled.set(src.enabled)
        self.var_name.set(src.name)
        self.var_type.set(src.type)
        self.params_box.delete("1.0", "end")
        self.params_box.insert("1.0", json.dumps(src.params, ensure_ascii=False, indent=2))
        self._render_smart_fields(src.params)
        self.refresh_list()

    def _build_from_form(self) -> SourceConfig | None:
        name = self.var_name.get().strip()
        if not name:
            messagebox.showwarning("Validation Error", "Please enter a source name.")
            return None
        try:
            raw_params = self.params_box.get("1.0", "end").strip() or "{}"
            params = json.loads(raw_params)
            if not isinstance(params, dict):
                raise ValueError("Parameters must be a JSON object.")
        except Exception as exc:
            messagebox.showwarning("Invalid JSON", f"Please fix the Parameters (JSON) field:\n{exc}")
            return None
        return SourceConfig(
            name=name,
            type=self.var_type.get().strip().lower(),
            enabled=bool(self.var_enabled.get()),
            params=params,
        )

    def _new_source(self) -> None:
        existing = {s.name for s in self.app.config_data.sources}
        n = len(existing) + 1
        name = f"new_source_{n}"
        while name in existing:
            n += 1
            name = f"new_source_{n}"
        self.app.config_data.sources.append(
            SourceConfig(name=name, type="rss", enabled=True, params={"url": "https://example.com/feed.xml"})
        )
        self.app.persist_config()
        self._select_source(len(self.app.config_data.sources) - 1)
        self.app.show_toast("Added new source.", kind="info")

    def _delete_source(self) -> None:
        if self._selected_index is None:
            return
        src = self.app.config_data.sources[self._selected_index]
        if not messagebox.askyesno("Delete Source", f"Delete source '{src.name}'?"):
            return
        del self.app.config_data.sources[self._selected_index]
        self._selected_index = 0 if self.app.config_data.sources else None
        self.app.persist_config()
        if self._selected_index is not None:
            self._select_source(self._selected_index)
        else:
            self.refresh_list()
        self.app.show_toast(f"Deleted source '{src.name}'.", kind="info")

    def _save_current_source(self) -> None:
        if self._selected_index is None:
            return
        built = self._build_from_form()
        if not built:
            return
        for idx, other in enumerate(self.app.config_data.sources):
            if idx != self._selected_index and other.name == built.name:
                messagebox.showwarning("Validation Error", f"A source named '{built.name}' already exists.")
                return
        self.app.config_data.sources[self._selected_index] = built
        self.app.persist_config()
        self.refresh_list()
        self.app.show_toast(f"Saved source '{built.name}'.", kind="success")

    def _test_selected_source(self) -> None:
        built = self._build_from_form()
        if not built:
            return
        self.set_test_output("Testing source in background...")
        self.btn_test.configure(state="disabled")
        self.app.test_single_source(built)

    def set_test_output(self, text: str) -> None:
        self.test_output.configure(state="normal")
        self.test_output.delete("1.0", "end")
        self.test_output.insert("1.0", text)
        self.test_output.configure(state="disabled")
        self.btn_test.configure(state="normal")
