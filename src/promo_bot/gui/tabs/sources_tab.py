"""Sources tab: manage deal collectors and test individual sources live."""

from __future__ import annotations

import json
from tkinter import messagebox
import customtkinter as ctk

from promo_bot.collectors.registry import SUPPORTED_SOURCE_TYPES
from promo_bot.models import SourceConfig


class SourcesTab(ctk.CTkFrame):
    """Visual management for deal sources (KaBuM, MeuPC, Telegram channels, Promobit, Pelando, RSS, JSON, HTML)."""

    def __init__(self, master, app) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app
        self._selected_index: int | None = None
        self._build_ui()
        self.refresh_list()

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=2)
        self.grid_rowconfigure(0, weight=1)

        left = ctk.CTkFrame(self)
        left.grid(row=0, column=0, sticky="nsew", padx=(6, 4), pady=6)
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(left, text="Deal Sources", font=ctk.CTkFont(size=14, weight="bold")).grid(
            row=0, column=0, sticky="w", padx=10, pady=(8, 4)
        )

        self.list_scroll = ctk.CTkScrollableFrame(left)
        self.list_scroll.grid(row=1, column=0, sticky="nsew", padx=6, pady=4)
        self.list_scroll.grid_columnconfigure(0, weight=1)

        btns = ctk.CTkFrame(left, fg_color="transparent")
        btns.grid(row=2, column=0, sticky="ew", padx=6, pady=6)
        ctk.CTkButton(btns, text="+ New Source", width=110, command=self._new_source).pack(side="left", padx=3)
        ctk.CTkButton(
            btns, text="Delete", width=85, fg_color="#b71c1c", hover_color="#7f0000", command=self._delete_source
        ).pack(side="right", padx=3)

        right = ctk.CTkFrame(self)
        right.grid(row=0, column=1, sticky="nsew", padx=(4, 6), pady=6)
        right.grid_columnconfigure(1, weight=1)
        right.grid_rowconfigure(5, weight=1)

        ctk.CTkLabel(right, text="Configure Source", font=ctk.CTkFont(size=14, weight="bold")).grid(
            row=0, column=0, columnspan=2, sticky="w", padx=10, pady=(8, 8)
        )

        self.var_enabled = ctk.BooleanVar(value=True)
        ctk.CTkSwitch(right, text="Source Enabled", variable=self.var_enabled).grid(
            row=1, column=0, columnspan=2, sticky="w", padx=10, pady=4
        )

        self.var_name = ctk.StringVar()
        ctk.CTkLabel(right, text="Unique name:").grid(row=2, column=0, sticky="w", padx=10, pady=4)
        ctk.CTkEntry(right, textvariable=self.var_name).grid(row=2, column=1, sticky="ew", padx=10, pady=4)

        self.var_type = ctk.StringVar(value="promobit")
        ctk.CTkLabel(right, text="Collector type:").grid(row=3, column=0, sticky="w", padx=10, pady=4)
        ctk.CTkOptionMenu(right, variable=self.var_type, values=list(SUPPORTED_SOURCE_TYPES)).grid(
            row=3, column=1, sticky="w", padx=10, pady=4
        )

        ctk.CTkLabel(right, text="Parameters (JSON):").grid(row=4, column=0, sticky="nw", padx=10, pady=4)
        self.params_box = ctk.CTkTextbox(right, height=130)
        self.params_box.grid(row=4, column=1, sticky="ew", padx=10, pady=4)

        ctk.CTkLabel(right, text="Test Output:").grid(row=5, column=0, sticky="nw", padx=10, pady=4)
        self.test_output = ctk.CTkTextbox(right, height=130, state="disabled")
        self.test_output.grid(row=5, column=1, sticky="nsew", padx=10, pady=4)

        actions = ctk.CTkFrame(right, fg_color="transparent")
        actions.grid(row=6, column=0, columnspan=2, sticky="ew", padx=10, pady=10)
        ctk.CTkButton(
            actions,
            text="💾 Save Source",
            fg_color="#2e7d32",
            hover_color="#1b5e20",
            command=self._save_current_source,
        ).pack(side="left", padx=(0, 8))
        self.btn_test = ctk.CTkButton(
            actions,
            text="🔍 Test Selected Source",
            command=self._test_selected_source,
        )
        self.btn_test.pack(side="left")

        if self.app.config_data.sources:
            self._select_source(0)

    def refresh_list(self) -> None:
        for child in self.list_scroll.winfo_children():
            child.destroy()

        for idx, src in enumerate(self.app.config_data.sources):
            icon = "✅" if src.enabled else "⏸"
            btn = ctk.CTkButton(
                self.list_scroll,
                text=f"{icon} {src.name} ({src.type})",
                anchor="w",
                fg_color="#1f538d" if idx == self._selected_index else "transparent",
                text_color=("black", "white"),
                command=lambda i=idx: self._select_source(i),
            )
            btn.grid(row=idx, column=0, sticky="ew", padx=3, pady=3)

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
        messagebox.showinfo("Saved", f"Source '{built.name}' saved!")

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
