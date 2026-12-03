"""Aba Configurações & GitHub: credenciais Telegram (.env), parâmetros do bot e sync Git/GitHub."""

from __future__ import annotations

from tkinter import messagebox
import customtkinter as ctk

from promo_bot.env_utils import read_telegram_env, save_telegram_env
from promo_bot.git_sync import get_sync_status
from promo_bot.notifiers.telegram import detect_telegram_chat_id


class SettingsTab(ctk.CTkFrame):
    """Configuração de Telegram, ajustes do motor e botões de sincronização GitHub."""

    def __init__(self, master, app) -> None:
        super().__init__(master, fg_color="transparent")
        self.app = app
        self._show_token = False
        self._build_ui()
        self.refresh_values()

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        scroll = ctk.CTkScrollableFrame(self)
        scroll.grid(row=0, column=0, sticky="nsew", padx=6, pady=6)
        scroll.grid_columnconfigure(0, weight=1)

        # 1. Telegram (.env local)
        tg_card = ctk.CTkFrame(scroll)
        tg_card.grid(row=0, column=0, sticky="ew", padx=4, pady=6)
        tg_card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(tg_card, text="1. Telegram (Salvo apenas no .env local)", font=ctk.CTkFont(size=14, weight="bold")).grid(
            row=0, column=0, columnspan=3, sticky="w", padx=10, pady=(8, 6)
        )

        self.var_token = ctk.StringVar()
        self.var_chat_id = ctk.StringVar()

        ctk.CTkLabel(tg_card, text="TELEGRAM_BOT_TOKEN:").grid(row=1, column=0, sticky="w", padx=10, pady=4)
        self.token_entry = ctk.CTkEntry(tg_card, textvariable=self.var_token, show="*", placeholder_text="Cole o token do @BotFather")
        self.token_entry.grid(row=1, column=1, sticky="ew", padx=6, pady=4)
        self.btn_toggle_tok = ctk.CTkButton(tg_card, text="Mostrar", width=80, command=self._toggle_token)
        self.btn_toggle_tok.grid(row=1, column=2, padx=(0, 10), pady=4)

        ctk.CTkLabel(tg_card, text="TELEGRAM_CHAT_ID:").grid(row=2, column=0, sticky="w", padx=10, pady=4)
        ctk.CTkEntry(tg_card, textvariable=self.var_chat_id, placeholder_text="Ex.: 123456789").grid(
            row=2, column=1, sticky="ew", padx=6, pady=4
        )
        self.btn_detect_chat = ctk.CTkButton(
            tg_card, text="Detectar Chat ID", width=130, command=self._detect_chat_id
        )
        self.btn_detect_chat.grid(row=2, column=2, padx=(0, 10), pady=4)

        tg_btns = ctk.CTkFrame(tg_card, fg_color="transparent")
        tg_btns.grid(row=3, column=0, columnspan=3, sticky="ew", padx=10, pady=(6, 10))
        ctk.CTkButton(tg_btns, text="💾 Salvar no .env", fg_color="#2e7d32", command=self._save_env).pack(
            side="left", padx=(0, 8)
        )
        ctk.CTkButton(tg_btns, text="📨 Testar Envio Telegram", command=self.app.send_test_telegram).pack(side="left")

        # 2. Parâmetros do Bot
        cfg_card = ctk.CTkFrame(scroll)
        cfg_card.grid(row=1, column=0, sticky="ew", padx=4, pady=6)
        cfg_card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(cfg_card, text="2. Comportamento e Deduplicação", font=ctk.CTkFont(size=14, weight="bold")).grid(
            row=0, column=0, columnspan=2, sticky="w", padx=10, pady=(8, 6)
        )

        self.var_retention = ctk.StringVar()
        self.var_price_drop = ctk.StringVar()
        self.var_max_alerts = ctk.StringVar()
        self.var_timeout = ctk.StringVar()

        params_fields = [
            ("Retenção de deduplicação (dias):", self.var_retention),
            ("Renotificar se preço cair pelo menos (%):", self.var_price_drop),
            ("Máximo de alertas por execução:", self.var_max_alerts),
            ("Timeout por requisição HTTP (segundos):", self.var_timeout),
        ]
        for idx, (lbl, var) in enumerate(params_fields, start=1):
            ctk.CTkLabel(cfg_card, text=lbl).grid(row=idx, column=0, sticky="w", padx=10, pady=4)
            ctk.CTkEntry(cfg_card, textvariable=var, width=140).grid(row=idx, column=1, sticky="w", padx=10, pady=4)

        ctk.CTkButton(
            cfg_card, text="💾 Salvar Configurações em targets.yaml", fg_color="#2e7d32", command=self._save_bot_settings
        ).grid(row=5, column=0, columnspan=2, sticky="w", padx=10, pady=(6, 10))

        # 3. Sincronização GitHub Actions
        gh_card = ctk.CTkFrame(scroll)
        gh_card.grid(row=2, column=0, sticky="ew", padx=4, pady=6)
        gh_card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(gh_card, text="3. Sincronização com GitHub Actions (Nuvem)", font=ctk.CTkFont(size=14, weight="bold")).grid(
            row=0, column=0, sticky="w", padx=10, pady=(8, 2)
        )
        self.var_git_status = ctk.StringVar(value="Verificando repositório...")
        ctk.CTkLabel(gh_card, textvariable=self.var_git_status, text_color="gray").grid(
            row=1, column=0, sticky="w", padx=10, pady=(0, 8)
        )

        gh_btns = ctk.CTkFrame(gh_card, fg_color="transparent")
        gh_btns.grid(row=2, column=0, sticky="ew", padx=10, pady=(0, 10))

        ctk.CTkButton(
            gh_btns,
            text="☁ Publicar Regras no GitHub",
            fg_color="#1f6aa5",
            command=self.app.sync_publish_config,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            gh_btns,
            text="⬇ Atualizar Histórico da Nuvem",
            fg_color="#546e7a",
            command=self.app.sync_pull_state,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            gh_btns,
            text="🔐 Enviar Segredos para o Actions",
            fg_color="#6a1b9a",
            hover_color="#4a148c",
            command=self._push_secrets,
        ).pack(side="left")

    def refresh_values(self) -> None:
        token, chat_id = read_telegram_env(self.app.base_dir)
        self.var_token.set(token)
        self.var_chat_id.set(chat_id)

        s = self.app.config_data.settings
        self.var_retention.set(str(s.retention_days))
        self.var_price_drop.set(str(s.price_drop_renotify_percent))
        self.var_max_alerts.set(str(s.max_alerts_per_run))
        self.var_timeout.set(str(s.request_timeout_seconds))

        st = get_sync_status(self.app.base_dir)
        if not st.is_git_repo:
            self.var_git_status.set("Git ainda não inicializado nesta pasta.")
        else:
            rem = st.remote_url if st.has_remote else "sem remote origin"
            gh = "gh autenticado" if st.gh_authenticated else "gh não autenticado"
            self.var_git_status.set(f"Branch: {st.branch}  •  Remote: {rem}  •  {gh}")

    def _toggle_token(self) -> None:
        self._show_token = not self._show_token
        self.token_entry.configure(show="" if self._show_token else "*")
        self.btn_toggle_tok.configure(text="Ocultar" if self._show_token else "Mostrar")

    def _save_env(self) -> None:
        token = self.var_token.get().strip()
        chat_id = self.var_chat_id.get().strip()
        if not token or not chat_id:
            messagebox.showwarning("Validação", "Preencha TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID.")
            return
        save_telegram_env(self.app.base_dir, token, chat_id)
        self.app.refresh_top_status()
        messagebox.showinfo("Salvo", "Credenciais salvas no arquivo local .env (ignorado pelo Git).")

    def _detect_chat_id(self) -> None:
        token = self.var_token.get().strip()
        if not token:
            messagebox.showwarning("Token necessário", "Cole seu TELEGRAM_BOT_TOKEN primeiro, envie /start ao bot e tente novamente.")
            return

        self.btn_detect_chat.configure(state="disabled", text="Detectando...")

        def worker() -> None:
            try:
                chats = detect_telegram_chat_id(token)
                err = None
            except Exception as exc:
                chats = []
                err = exc

            def done() -> None:
                self.btn_detect_chat.configure(state="normal", text="Detectar Chat ID")
                if err is not None:
                    messagebox.showerror("Erro", str(err))
                    return
                if not chats:
                    messagebox.showinfo(
                        "Nenhuma mensagem",
                        "Envie /start para o seu bot no Telegram agora e clique em 'Detectar Chat ID' novamente.",
                    )
                    return
                self.var_chat_id.set(chats[0]["chat_id"])
                messagebox.showinfo(
                    "Chat ID detectado",
                    f"Encontrado: {chats[0]['label']} ({chats[0]['chat_id']}). Clique em 'Salvar no .env'.",
                )

            self.app.after(0, done)

        self.app._run_in_bg(worker)

    def _save_bot_settings(self) -> None:
        try:
            s = self.app.config_data.settings
            s.retention_days = max(1, int(self.var_retention.get()))
            s.price_drop_renotify_percent = max(0.0, float(self.var_price_drop.get().replace(",", ".")))
            s.max_alerts_per_run = max(1, int(self.var_max_alerts.get()))
            s.request_timeout_seconds = max(3, int(self.var_timeout.get()))
        except ValueError:
            messagebox.showwarning("Validação", "Todos os parâmetros devem ser números válidos.")
            return
        self.app.persist_config()
        messagebox.showinfo("Salvo", "Configurações atualizadas em config/targets.yaml!")

    def _push_secrets(self) -> None:
        token = self.var_token.get().strip()
        chat_id = self.var_chat_id.get().strip()
        if not token or not chat_id:
            messagebox.showwarning("Validação", "Preencha e salve o Token e Chat ID primeiro.")
            return
        self.app.sync_push_secrets(token, chat_id)
