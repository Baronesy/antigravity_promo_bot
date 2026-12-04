"""Settings view: 3-step Telegram onboarding (.env) and GitHub Actions cloud sync."""

from __future__ import annotations

from tkinter import messagebox
import customtkinter as ctk

from promo_bot.env_utils import read_telegram_env, save_telegram_env
from promo_bot.git_sync import get_sync_status
from promo_bot.gui.theme import (
    ACCENT_CYAN,
    ACCENT_PRIMARY,
    ACCENT_PRIMARY_HOVER,
    ACCENT_VIOLET,
    ACCENT_VIOLET_HOVER,
    BG_CARD_ALT,
    NEUTRAL_BTN,
    NEUTRAL_BTN_HOVER,
    SUCCESS,
    SUCCESS_HOVER,
    TEXT_MUTED,
    TEXT_PRIMARY,
    make_card,
    make_pill,
    ui_font,
)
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

        scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        scroll.grid(row=0, column=0, sticky="nsew")
        scroll.grid_columnconfigure(0, weight=1)

        # 0. Quick Onboarding Steps
        guide = make_card(scroll, corner_radius=12)
        guide.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        for col in range(3):
            guide.grid_columnconfigure(col, weight=1)

        ctk.CTkLabel(guide, text="Quick Telegram Setup Guide", font=ui_font(14, "bold"), text_color=TEXT_PRIMARY).grid(
            row=0, column=0, columnspan=3, sticky="w", padx=14, pady=(12, 8)
        )
        steps = [
            ("Step 1", "Create Bot", "Message @BotFather on Telegram, run /newbot, and copy your Bot Token."),
            ("Step 2", "Start Chat", "Open your newly created bot in Telegram and send /start."),
            ("Step 3", "Connect & Sync", "Paste token below, click Detect Chat ID, Save to .env, and Upload Secrets."),
        ]
        for idx, (badge, title, desc) in enumerate(steps):
            box = ctk.CTkFrame(guide, fg_color=BG_CARD_ALT, corner_radius=10)
            box.grid(row=1, column=idx, sticky="nsew", padx=(14 if idx == 0 else 6, 14 if idx == 2 else 6), pady=(0, 12))
            make_pill(box, badge, fg_color=ACCENT_CYAN, text_color="#FFFFFF", font_size=10).pack(
                anchor="w", padx=10, pady=(10, 4)
            )
            ctk.CTkLabel(box, text=title, font=ui_font(13, "bold"), text_color=TEXT_PRIMARY).pack(
                anchor="w", padx=10
            )
            ctk.CTkLabel(
                box,
                text=desc,
                font=ui_font(11),
                text_color=TEXT_MUTED,
                wraplength=220,
                justify="left",
            ).pack(anchor="w", padx=10, pady=(2, 10))

        # 1. Telegram Credentials (.env)
        tg_card = make_card(scroll, corner_radius=12)
        tg_card.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        tg_card.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            tg_card,
            text="1. Telegram Credentials (Local .env — never committed to Git)",
            font=ui_font(14, "bold"),
            text_color=TEXT_PRIMARY,
        ).grid(row=0, column=0, columnspan=3, sticky="w", padx=14, pady=(12, 8))

        self.var_token = ctk.StringVar()
        self.var_chat_id = ctk.StringVar()

        ctk.CTkLabel(tg_card, text="TELEGRAM_BOT_TOKEN", font=ui_font(12), text_color=TEXT_MUTED).grid(
            row=1, column=0, sticky="w", padx=14, pady=5
        )
        self.token_entry = ctk.CTkEntry(
            tg_card,
            textvariable=self.var_token,
            show="*",
            placeholder_text="Paste token from @BotFather",
            height=34,
        )
        self.token_entry.grid(row=1, column=1, sticky="ew", padx=6, pady=5)
        self.btn_toggle_tok = ctk.CTkButton(
            tg_card,
            text="Show",
            width=84,
            height=34,
            corner_radius=8,
            fg_color=NEUTRAL_BTN,
            hover_color=NEUTRAL_BTN_HOVER,
            command=self._toggle_token,
        )
        self.btn_toggle_tok.grid(row=1, column=2, padx=(4, 14), pady=5)

        ctk.CTkLabel(tg_card, text="TELEGRAM_CHAT_ID", font=ui_font(12), text_color=TEXT_MUTED).grid(
            row=2, column=0, sticky="w", padx=14, pady=5
        )
        ctk.CTkEntry(tg_card, textvariable=self.var_chat_id, placeholder_text="e.g. 123456789", height=34).grid(
            row=2, column=1, sticky="ew", padx=6, pady=5
        )
        self.btn_detect_chat = ctk.CTkButton(
            tg_card,
            text="Detect Chat ID",
            width=130,
            height=34,
            corner_radius=8,
            font=ui_font(12, "bold"),
            fg_color=ACCENT_PRIMARY,
            hover_color=ACCENT_PRIMARY_HOVER,
            command=self._detect_chat_id,
        )
        self.btn_detect_chat.grid(row=2, column=2, padx=(4, 14), pady=5)

        tg_btns = ctk.CTkFrame(tg_card, fg_color="transparent")
        tg_btns.grid(row=3, column=0, columnspan=3, sticky="ew", padx=14, pady=(8, 14))
        ctk.CTkButton(
            tg_btns,
            text="💾 Save to .env",
            height=34,
            corner_radius=8,
            font=ui_font(12, "bold"),
            fg_color=SUCCESS,
            hover_color=SUCCESS_HOVER,
            command=self._save_env,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            tg_btns,
            text="📨 Send Test Telegram Alert",
            height=34,
            corner_radius=8,
            font=ui_font(12, "bold"),
            fg_color=ACCENT_PRIMARY,
            hover_color=ACCENT_PRIMARY_HOVER,
            command=self.app.send_test_telegram,
        ).pack(side="left")

        # 2. GitHub Actions Synchronization
        gh_card = make_card(scroll, corner_radius=12)
        gh_card.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        gh_card.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            gh_card,
            text="2. GitHub Actions Cloud Sync",
            font=ui_font(14, "bold"),
            text_color=TEXT_PRIMARY,
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(12, 4))

        self.var_git_status = ctk.StringVar(value="Checking repository...")
        ctk.CTkLabel(gh_card, textvariable=self.var_git_status, font=ui_font(12), text_color=TEXT_MUTED).grid(
            row=1, column=0, sticky="w", padx=14, pady=(0, 10)
        )

        gh_btns = ctk.CTkFrame(gh_card, fg_color="transparent")
        gh_btns.grid(row=2, column=0, sticky="ew", padx=14, pady=(0, 14))

        ctk.CTkButton(
            gh_btns,
            text="☁ Publish Rules & Parameters",
            height=34,
            corner_radius=8,
            font=ui_font(12, "bold"),
            fg_color=ACCENT_PRIMARY,
            hover_color=ACCENT_PRIMARY_HOVER,
            command=self.app.sync_publish_config,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            gh_btns,
            text="⬇ Pull Cloud History",
            height=34,
            corner_radius=8,
            font=ui_font(12),
            fg_color=NEUTRAL_BTN,
            hover_color=NEUTRAL_BTN_HOVER,
            command=self.app.sync_pull_state,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            gh_btns,
            text="🔐 Upload Secrets to Actions",
            height=34,
            corner_radius=8,
            font=ui_font(12, "bold"),
            fg_color=ACCENT_VIOLET,
            hover_color=ACCENT_VIOLET_HOVER,
            command=self._push_secrets,
        ).pack(side="left")

        # 3. Shortcut to Parameters
        tip_card = make_card(scroll, corner_radius=12)
        tip_card.grid(row=3, column=0, sticky="ew")
        tip_card.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            tip_card,
            text="3. Schedule, Retention & HTTP Tuning",
            font=ui_font(14, "bold"),
            text_color=TEXT_PRIMARY,
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(12, 2))
        ctk.CTkLabel(
            tip_card,
            text="Customize search intervals, retention windows, alert caps, HTTP retries, and GUI appearance in the Parameters view.",
            font=ui_font(12),
            text_color=TEXT_MUTED,
            wraplength=600,
            justify="left",
        ).grid(row=1, column=0, sticky="w", padx=14, pady=(0, 12))
        ctk.CTkButton(
            tip_card,
            text="Open Parameters 🎛",
            width=150,
            height=32,
            corner_radius=8,
            font=ui_font(12, "bold"),
            fg_color=NEUTRAL_BTN,
            hover_color=NEUTRAL_BTN_HOVER,
            command=lambda: self.app.select_view("Parameters"),
        ).grid(row=0, column=1, rowspan=2, padx=14, pady=12)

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
        self.app.show_toast("Telegram credentials saved to local .env.", kind="success")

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
                    self.app.show_toast(f"Detection failed: {err}", kind="error")
                    messagebox.showerror("Detection Error", str(err))
                    return
                if not chats:
                    self.app.show_toast("No /start messages found yet. Send /start to your bot and try again.", kind="warning")
                    return
                self.var_chat_id.set(chats[0]["chat_id"])
                self.app.show_toast(
                    f"Detected {chats[0]['label']} ({chats[0]['chat_id']}). Click 'Save to .env'.",
                    kind="success",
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
