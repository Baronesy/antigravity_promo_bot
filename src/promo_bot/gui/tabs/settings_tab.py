"""Settings tab: local Telegram credentials (.env) and GitHub Actions cloud sync."""

from __future__ import annotations

from tkinter import messagebox
import customtkinter as ctk

from promo_bot.env_utils import read_telegram_env, save_telegram_env
from promo_bot.git_sync import get_sync_status
from promo_bot.notifiers.telegram import detect_telegram_chat_id


class SettingsTab(ctk.CTkFrame):
    """Telegram credentials setup and GitHub Actions synchronization actions."""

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

        ctk.CTkLabel(
            tg_card,
            text="1. Telegram Credentials (Stored locally in .env — never committed)",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).grid(row=0, column=0, columnspan=3, sticky="w", padx=10, pady=(8, 6))

        self.var_token = ctk.StringVar()
        self.var_chat_id = ctk.StringVar()

        ctk.CTkLabel(tg_card, text="TELEGRAM_BOT_TOKEN:").grid(row=1, column=0, sticky="w", padx=10, pady=4)
        self.token_entry = ctk.CTkEntry(
            tg_card, textvariable=self.var_token, show="*", placeholder_text="Paste token from @BotFather"
        )
        self.token_entry.grid(row=1, column=1, sticky="ew", padx=6, pady=4)
        self.btn_toggle_tok = ctk.CTkButton(tg_card, text="Show", width=80, command=self._toggle_token)
        self.btn_toggle_tok.grid(row=1, column=2, padx=(0, 10), pady=4)

        ctk.CTkLabel(tg_card, text="TELEGRAM_CHAT_ID:").grid(row=2, column=0, sticky="w", padx=10, pady=4)
        ctk.CTkEntry(tg_card, textvariable=self.var_chat_id, placeholder_text="e.g. 123456789").grid(
            row=2, column=1, sticky="ew", padx=6, pady=4
        )
        self.btn_detect_chat = ctk.CTkButton(
            tg_card, text="Detect Chat ID", width=130, command=self._detect_chat_id
        )
        self.btn_detect_chat.grid(row=2, column=2, padx=(0, 10), pady=4)

        tg_btns = ctk.CTkFrame(tg_card, fg_color="transparent")
        tg_btns.grid(row=3, column=0, columnspan=3, sticky="ew", padx=10, pady=(6, 10))
        ctk.CTkButton(tg_btns, text="💾 Save to .env", fg_color="#2e7d32", command=self._save_env).pack(
            side="left", padx=(0, 8)
        )
        ctk.CTkButton(tg_btns, text="📨 Send Test Telegram Alert", command=self.app.send_test_telegram).pack(
            side="left"
        )

        # 2. GitHub Actions Synchronization
        gh_card = ctk.CTkFrame(scroll)
        gh_card.grid(row=1, column=0, sticky="ew", padx=4, pady=6)
        gh_card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            gh_card,
            text="2. GitHub Actions Cloud Sync",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).grid(row=0, column=0, sticky="w", padx=10, pady=(8, 2))
        self.var_git_status = ctk.StringVar(value="Checking repository...")
        ctk.CTkLabel(gh_card, textvariable=self.var_git_status, text_color="gray").grid(
            row=1, column=0, sticky="w", padx=10, pady=(0, 8)
        )

        gh_btns = ctk.CTkFrame(gh_card, fg_color="transparent")
        gh_btns.grid(row=2, column=0, sticky="ew", padx=10, pady=(0, 10))

        ctk.CTkButton(
            gh_btns,
            text="☁ Publish Rules & Parameters",
            fg_color="#1f6aa5",
            command=self.app.sync_publish_config,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            gh_btns,
            text="⬇ Pull Cloud History",
            fg_color="#546e7a",
            command=self.app.sync_pull_state,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            gh_btns,
            text="🔐 Upload Secrets to Actions",
            fg_color="#6a1b9a",
            hover_color="#4a148c",
            command=self._push_secrets,
        ).pack(side="left")

        # 3. Tip pointing to Parameters tab
        tip_card = ctk.CTkFrame(scroll)
        tip_card.grid(row=2, column=0, sticky="ew", padx=4, pady=6)
        ctk.CTkLabel(
            tip_card,
            text="3. Schedule, Retention, Timeouts & Advanced Tuning",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", padx=10, pady=(8, 2))
        ctk.CTkLabel(
            tip_card,
            text="All search intervals, retention windows, alert limits, HTTP retries, and GUI preferences are managed in the 'Parameters' tab (backed by parameters.py).",
            text_color="gray",
            wraplength=760,
            justify="left",
        ).pack(anchor="w", padx=10, pady=(0, 10))

    def refresh_values(self) -> None:
        token, chat_id = read_telegram_env(self.app.base_dir)
        self.var_token.set(token)
        self.var_chat_id.set(chat_id)

        st = get_sync_status(self.app.base_dir)
        if not st.is_git_repo:
            self.var_git_status.set("Git repository is not initialized in this folder yet.")
        else:
            rem = st.remote_url if st.has_remote else "no 'origin' remote configured"
            gh = "gh authenticated" if st.gh_authenticated else "gh not authenticated"
            self.var_git_status.set(f"Branch: {st.branch}  •  Remote: {rem}  •  {gh}")

    def _toggle_token(self) -> None:
        self._show_token = not self._show_token
        self.token_entry.configure(show="" if self._show_token else "*")
        self.btn_toggle_tok.configure(text="Hide" if self._show_token else "Show")

    def _save_env(self) -> None:
        token = self.var_token.get().strip()
        chat_id = self.var_chat_id.get().strip()
        if not token or not chat_id:
            messagebox.showwarning("Validation Error", "Enter both TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID.")
            return
        save_telegram_env(self.app.base_dir, token, chat_id)
        self.app.refresh_top_status()
        messagebox.showinfo("Saved", "Credentials saved to local .env (ignored by Git).")

    def _detect_chat_id(self) -> None:
        token = self.var_token.get().strip()
        if not token:
            messagebox.showwarning(
                "Token Required",
                "Paste your TELEGRAM_BOT_TOKEN first, send /start to your bot on Telegram, then retry.",
            )
            return

        self.btn_detect_chat.configure(state="disabled", text="Detecting...")

        def worker() -> None:
            try:
                chats = detect_telegram_chat_id(token, timeout=self.app.parameters.request_timeout_seconds)
                err = None
            except Exception as exc:
                chats = []
                err = exc

            def done() -> None:
                self.btn_detect_chat.configure(state="normal", text="Detect Chat ID")
                if err is not None:
                    messagebox.showerror("Detection Error", str(err))
                    return
                if not chats:
                    messagebox.showinfo(
                        "No Messages Found",
                        "Send /start to your bot on Telegram now, then click 'Detect Chat ID' again.",
                    )
                    return
                self.var_chat_id.set(chats[0]["chat_id"])
                messagebox.showinfo(
                    "Chat ID Detected",
                    f"Found: {chats[0]['label']} ({chats[0]['chat_id']}). Click 'Save to .env' to persist.",
                )

            self.app.after(0, done)

        self.app._run_in_bg(worker)

    def _push_secrets(self) -> None:
        token = self.var_token.get().strip()
        chat_id = self.var_chat_id.get().strip()
        if not token or not chat_id:
            messagebox.showwarning("Validation Error", "Fill in and save Token and Chat ID first.")
            return
        self.app.sync_push_secrets(token, chat_id)
