"""Design system constants, font helpers, card builders, and artwork loaders."""

from __future__ import annotations

from pathlib import Path
import customtkinter as ctk

# Harmonized light/dark tuples (light, dark) matching Antigravity Promo Bot artwork
BG_APP = ("#F1F5F9", "#0B1120")
BG_SIDEBAR = ("#E2E8F0", "#0F172A")
BG_CARD = ("#FFFFFF", "#162033")
BG_CARD_ALT = ("#F8FAFC", "#1E293B")
BG_CONSOLE = ("#0F172A", "#090E1A")
BORDER = ("#CBD5E1", "#26354D")

TEXT_PRIMARY = ("#0F172A", "#F8FAFC")
TEXT_MUTED = ("#475569", "#94A3B8")
TEXT_CONSOLE = ("#E2E8F0", "#E2E8F0")

ACCENT_PRIMARY = ("#2563EB", "#3B82F6")
ACCENT_PRIMARY_HOVER = ("#1D4ED8", "#2563EB")
ACCENT_CYAN = ("#0284C7", "#38BDF8")
ACCENT_VIOLET = ("#4F46E5", "#6366F1")
ACCENT_VIOLET_HOVER = ("#4338CA", "#4F46E5")
ACCENT_AMBER = ("#D97706", "#F59E0B")
ACCENT_AMBER_HOVER = ("#B45309", "#D97706")

SUCCESS = ("#059669", "#10B981")
SUCCESS_HOVER = ("#047857", "#059669")
DANGER = ("#DC2626", "#EF4444")
DANGER_HOVER = ("#B91C1C", "#DC2626")
NEUTRAL_BTN = ("#475569", "#334155")
NEUTRAL_BTN_HOVER = ("#334155", "#475569")

SIDEBAR_ACTIVE_BG = ("#DBEAFE", "#1E293B")
SIDEBAR_HOVER_BG = ("#E2E8F0", "#172136")
NAV_ACTIVE_TEXT = ("#1D4ED8", "#38BDF8")

SOURCE_TYPE_COLORS: dict[str, tuple[str, str]] = {
    "kabum": ("#EA580C", "#F97316"),
    "telegram_channel": ("#0284C7", "#0EA5E9"),
    "meupc": ("#7C3AED", "#8B5CF6"),
    "promobit": ("#059669", "#10B981"),
    "pelando": ("#D97706", "#F59E0B"),
    "html": ("#4F46E5", "#6366F1"),
    "json": ("#0D9488", "#14B8A6"),
    "rss": ("#CA8A04", "#EAB308"),
    "fixture": ("#64748B", "#64748B"),
}

_PACKAGE_ROOT = Path(__file__).resolve().parents[3]


def ui_font(size: int = 13, weight: str = "normal", mono: bool = False) -> ctk.CTkFont:
    """Builds a consistent UI or monospace font."""
    family = "Consolas" if mono else "Segoe UI"
    return ctk.CTkFont(family=family, size=size, weight=weight)


def make_card(master, corner_radius: int = 12, fg_color=BG_CARD, **kwargs) -> ctk.CTkFrame:
    """Creates a standardized rounded card with subtle theme-aware border."""
    defaults = {
        "corner_radius": corner_radius,
        "fg_color": fg_color,
        "border_width": 1,
        "border_color": BORDER,
    }
    defaults.update(kwargs)
    return ctk.CTkFrame(master, **defaults)


def make_pill(
    master,
    text: str,
    fg_color=BG_CARD_ALT,
    text_color=TEXT_PRIMARY,
    font_size: int = 11,
) -> ctk.CTkLabel:
    """Creates a compact rounded status/category pill."""
    return ctk.CTkLabel(
        master,
        text=f"  {text}  ",
        fg_color=fg_color,
        text_color=text_color,
        corner_radius=8,
        font=ui_font(font_size, "bold"),
        height=24,
    )


def _resolve_asset(base_dir: Path, filename: str) -> Path | None:
    candidate = Path(base_dir) / "assets" / filename
    if candidate.exists():
        return candidate
    fallback = _PACKAGE_ROOT / "assets" / filename
    if fallback.exists():
        return fallback
    return None


def get_icon_ico_path(base_dir: Path) -> Path | None:
    """Locates assets/antigravity_logo.ico with fallback to repository root."""
    return _resolve_asset(base_dir, "antigravity_logo.ico")


def load_logo_ctk_image(base_dir: Path, size: tuple[int, int] = (64, 64)) -> ctk.CTkImage | None:
    """Loads assets/antigravity_logo.png as a high-DPI CTkImage, or returns None gracefully."""
    asset = _resolve_asset(base_dir, "antigravity_logo.png")
    if asset is None:
        return None
    try:
        from PIL import Image

        with Image.open(asset) as img:
            rgba = img.convert("RGBA")
            return ctk.CTkImage(light_image=rgba, dark_image=rgba, size=size)
    except Exception:
        return None
