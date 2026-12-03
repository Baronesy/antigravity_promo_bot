"""Aba Regras: criar, editar, duplicar, ativar e excluir regras de filtragem."""

from __future__ import annotations

from tkinter import messagebox
import customtkinter as ctk

from promo_bot.gui.helpers import parse_csv_keywords, parse_optional_float_entry, slugify_rule_id
from promo_bot.models import FilterRule


class RulesTab(ctk.CTkFrame):
    """Gerenciamento visual das regras de monitoramento (PC Gamer e outros produtos)."""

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

        # Painel esquerdo: lista de regras
        left = ctk.CTkFrame(self)
        left.grid(row=0, column=0, sticky="nsew", padx=(6, 4), pady=6)
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(2, weight=1)

        ctk.CTkLabel(left, text="Regras Configuradas", font=ctk.CTkFont(size=14, weight="bold")).grid(
            row=0, column=0, sticky="w", padx=10, pady=(8, 4)
        )

        self.search_var = ctk.StringVar()
        self.search_var.trace_add("write", lambda *_: self.refresh_list())
        ctk.CTkEntry(left, textvariable=self.search_var, placeholder_text="Filtrar regras...").grid(
            row=1, column=0, sticky="ew", padx=8, pady=(0, 6)
        )

        self.list_scroll = ctk.CTkScrollableFrame(left)
        self.list_scroll.grid(row=2, column=0, sticky="nsew", padx=6, pady=4)
        self.list_scroll.grid_columnconfigure(0, weight=1)

        btn_bar = ctk.CTkFrame(left, fg_color="transparent")
        btn_bar.grid(row=3, column=0, sticky="ew", padx=6, pady=6)
        ctk.CTkButton(btn_bar, text="+ Nova Regra", width=110, command=self._new_rule).pack(side="left", padx=3)
        ctk.CTkButton(btn_bar, text="Duplicar", width=85, command=self._duplicate_rule).pack(side="left", padx=3)
        ctk.CTkButton(
            btn_bar, text="Excluir", width=80, fg_color="#b71c1c", hover_color="#7f0000", command=self._delete_rule
        ).pack(side="right", padx=3)

        # Painel direito: formulário de edição
        right = ctk.CTkScrollableFrame(self)
        right.grid(row=0, column=1, sticky="nsew", padx=(4, 6), pady=6)
        right.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(right, text="Editar Regra Selecionada", font=ctk.CTkFont(size=14, weight="bold")).grid(
            row=0, column=0, columnspan=2, sticky="w", padx=10, pady=(8, 8)
        )

        self.var_enabled = ctk.BooleanVar(value=True)
        ctk.CTkSwitch(right, text="Regra Ativa", variable=self.var_enabled).grid(
            row=1, column=0, columnspan=2, sticky="w", padx=10, pady=4
        )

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

        fields = [
            ("Nome da regra:", self.var_name, "Ex.: Placas de Vídeo RTX"),
            ("ID único:", self.var_id, "Ex.: gpu_rtx"),
            ("Categoria:", self.var_category, "Ex.: Hardware PC Gamer ou Outros Produtos"),
            ("Fontes (opcional, vírgula):", self.var_sources, "Vazio = monitora todas as fontes ativas"),
            ("Qualquer palavra (vírgula):", self.var_any_kw, "Ex.: rtx 4060, rtx 4070, air fryer"),
            ("Todas obrigatórias (vírgula):", self.var_all_kw, "Opcional: exige todas no título"),
            ("Excluir termos (vírgula):", self.var_excl_kw, "Ex.: notebook, laptop, cabo, usado"),
            ("Preço mínimo (R$):", self.var_min_price, "Opcional (ex.: 500)"),
            ("Preço máximo (R$):", self.var_max_price, "Opcional (ex.: 3500)"),
            ("Desconto mínimo (%):", self.var_min_disc, "Opcional (ex.: 15)"),
        ]

        row_idx = 2
        for label_text, var, placeholder in fields:
            ctk.CTkLabel(right, text=label_text).grid(row=row_idx, column=0, sticky="w", padx=10, pady=4)
            ctk.CTkEntry(right, textvariable=var, placeholder_text=placeholder).grid(
                row=row_idx, column=1, sticky="ew", padx=10, pady=4
            )
            row_idx += 1

        ctk.CTkCheckBox(
            right,
            text="Exigir preço conhecido quando houver faixa min/max",
            variable=self.var_require_price,
        ).grid(row=row_idx, column=0, columnspan=2, sticky="w", padx=10, pady=8)
        row_idx += 1

        ctk.CTkButton(
            right,
            text="💾 Salvar Regra em targets.yaml",
            fg_color="#2e7d32",
            hover_color="#1b5e20",
            command=self._save_current_rule,
        ).grid(row=row_idx, column=0, columnspan=2, sticky="ew", padx=10, pady=10)

        if self.app.config_data.rules:
            self._select_rule(0)

    def refresh_list(self) -> None:
        for child in self.list_scroll.winfo_children():
            child.destroy()

        query = self.search_var.get().strip().lower()
        for idx, rule in enumerate(self.app.config_data.rules):
            if query and query not in rule.name.lower() and query not in rule.category.lower():
                continue
            card = ctk.CTkFrame(self.list_scroll)
            card.grid(row=idx, column=0, sticky="ew", padx=2, pady=3)
            card.grid_columnconfigure(0, weight=1)

            status_icon = "✅" if rule.enabled else "⏸"
            price_txt = f"≤ R$ {rule.max_price:g}" if rule.max_price else "sem teto"
            btn = ctk.CTkButton(
                card,
                text=f"{status_icon} {rule.name}\n[{rule.category} • {price_txt}]",
                anchor="w",
                fg_color="#1f538d" if idx == self._selected_index else "transparent",
                text_color=("black", "white"),
                command=lambda i=idx: self._select_rule(i),
            )
            btn.grid(row=0, column=0, sticky="ew", padx=3, pady=3)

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
        new_id = f"regra_{idx}"
        while new_id in existing_ids:
            idx += 1
            new_id = f"regra_{idx}"

        new_rule = FilterRule(
            id=new_id,
            name="Nova Regra",
            category="Outros Produtos",
            enabled=True,
            any_keywords=["palavra chave"],
            max_price=500.0,
        )
        self.app.config_data.rules.append(new_rule)
        self.app.persist_config()
        self._select_rule(len(self.app.config_data.rules) - 1)

    def _duplicate_rule(self) -> None:
        if self._selected_index is None:
            return
        src = self.app.config_data.rules[self._selected_index]
        existing_ids = {r.id for r in self.app.config_data.rules}
        new_id = f"{src.id}_copia"
        n = 2
        while new_id in existing_ids:
            new_id = f"{src.id}_copia_{n}"
            n += 1
        copy_rule = FilterRule(
            id=new_id,
            name=f"{src.name} (Cópia)",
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

    def _delete_rule(self) -> None:
        if self._selected_index is None:
            return
        rule = self.app.config_data.rules[self._selected_index]
        if not messagebox.askyesno("Excluir Regra", f"Remover a regra '{rule.name}'?"):
            return
        del self.app.config_data.rules[self._selected_index]
        self._selected_index = 0 if self.app.config_data.rules else None
        self.app.persist_config()
        if self._selected_index is not None:
            self._select_rule(self._selected_index)
        else:
            self.refresh_list()

    def _save_current_rule(self) -> None:
        if self._selected_index is None:
            return
        name = self.var_name.get().strip()
        if not name:
            messagebox.showwarning("Validação", "Informe o nome da regra.")
            return

        rule_id = self.var_id.get().strip() or slugify_rule_id(name)
        for idx, other in enumerate(self.app.config_data.rules):
            if idx != self._selected_index and other.id == rule_id:
                messagebox.showwarning("Validação", f"Já existe outra regra com ID '{rule_id}'.")
                return

        try:
            min_p = parse_optional_float_entry(self.var_min_price.get())
            max_p = parse_optional_float_entry(self.var_max_price.get())
            min_d = parse_optional_float_entry(self.var_min_disc.get())
        except ValueError:
            messagebox.showwarning("Validação", "Preços e desconto mínimo devem ser numéricos.")
            return

        self.app.config_data.rules[self._selected_index] = FilterRule(
            id=rule_id,
            name=name,
            category=self.var_category.get().strip() or "Geral",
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
        messagebox.showinfo("Salvo", f"Regra '{name}' salva em config/targets.yaml!")
