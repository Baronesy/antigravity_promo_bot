"""Aba Histórico: consultar, filtrar, remover itens e puxar histórico da nuvem."""

from __future__ import annotations

from tkinter import messagebox
import webbrowser
import customtkinter as ctk

from promo_bot.notifiers.base import format_brl_currency
from promo_bot.state import SeenOffersStore


class HistoryTab(ctk.CTkFrame):
    """Visualização e manutenção de data/seen_offers.json."""

    def __init__(self, master, app) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app
        self._build_ui()
        self.refresh_history()

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        top = ctk.CTkFrame(self)
        top.grid(row=0, column=0, sticky="ew", padx=6, pady=6)

        self.search_var = ctk.StringVar()
        self.search_var.trace_add("write", lambda *_: self.refresh_history())
        ctk.CTkEntry(top, textvariable=self.search_var, placeholder_text="Buscar no histórico...", width=280).pack(
            side="left", padx=8, pady=8
        )

        ctk.CTkButton(top, text="🔄 Recarregar", width=110, command=self.refresh_history).pack(side="left", padx=4, pady=8)
        ctk.CTkButton(
            top,
            text="☁ Atualizar da Nuvem",
            fg_color="#1f6aa5",
            command=self.app.sync_pull_state,
        ).pack(side="left", padx=4, pady=8)
        ctk.CTkButton(
            top,
            text="🗑 Limpar Tudo",
            fg_color="#b71c1c",
            hover_color="#7f0000",
            command=self._clear_all,
        ).pack(side="right", padx=8, pady=8)

        self.items_scroll = ctk.CTkScrollableFrame(self)
        self.items_scroll.grid(row=1, column=0, sticky="nsew", padx=6, pady=(0, 6))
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

        if not items:
            ctk.CTkLabel(self.items_scroll, text="Nenhuma oferta registrada no histórico.", text_color="gray").grid(
                row=0, column=0, sticky="w", padx=8, pady=12
            )
            return

        for idx, item in enumerate(items[:150]):
            card = ctk.CTkFrame(self.items_scroll)
            card.grid(row=idx, column=0, sticky="ew", padx=4, pady=3)
            card.grid_columnconfigure(0, weight=1)

            price = format_brl_currency(item.get("last_price"))
            rules = ", ".join(item.get("rules") or [])
            notified_at = str(item.get("last_notified_at") or "")[:19].replace("T", " ")
            title = item.get("title") or item.get("offer_id")
            text = f"{title}\n{price}  •  {item.get('store') or item.get('source_name')}  •  {notified_at} UTC  •  [{rules}]"

            ctk.CTkLabel(card, text=text, justify="left", anchor="w", wraplength=640).grid(
                row=0, column=0, sticky="w", padx=8, pady=6
            )
            url = item.get("url") or ""
            if url:
                ctk.CTkButton(card, text="Abrir", width=70, command=lambda u=url: webbrowser.open(u)).grid(
                    row=0, column=1, padx=4, pady=6
                )
            ctk.CTkButton(
                card,
                text="Remover",
                width=80,
                fg_color="#546e7a",
                command=lambda oid=item["offer_id"]: self._remove_item(oid),
            ).grid(row=0, column=2, padx=(4, 8), pady=6)

    def _remove_item(self, offer_id: str) -> None:
        store = SeenOffersStore(self.app.state_path)
        store.load()
        if store.remove(offer_id):
            store.save()
        self.refresh_history()

    def _clear_all(self) -> None:
        if not messagebox.askyesno("Limpar Histórico", "Apagar todo o histórico de ofertas já notificadas?"):
            return
        store = SeenOffersStore(self.app.state_path)
        store.load()
        store.clear()
        store.save()
        self.refresh_history()
