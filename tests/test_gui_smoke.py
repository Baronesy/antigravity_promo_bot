from pathlib import Path
import tkinter as tk
import customtkinter as ctk
import pytest

from promo_bot.gui.app import PromoBotApp, parse_csv_keywords, slugify_rule_id
from promo_bot.gui.theme import get_icon_ico_path, load_logo_ctk_image
from promo_bot.parameters_manager import BotParameters, load_parameters


def test_gui_helpers():
    assert parse_csv_keywords(" rtx 4060 , , rtx 4070 ") == ["rtx 4060", "rtx 4070"]
    assert slugify_rule_id("NVIDIA RTX GPUs!") == "nvidia_rtx_gpus"
    assert slugify_rule_id("   ") == "new_rule"


def test_brand_assets_exist_and_load():
    root = Path(".")
    assert (root / "assets" / "antigravity_logo.png").exists()
    assert get_icon_ico_path(root) is not None
    img = load_logo_ctk_image(root, (64, 64))
    assert isinstance(img, ctk.CTkImage)


def test_gui_app_instantiation_views_and_parameters_apply_smoke(tmp_path: Path):
    cfg_dir = tmp_path / "config"
    data_dir = tmp_path / "data"
    wf_dir = tmp_path / ".github" / "workflows"
    cfg_dir.mkdir()
    data_dir.mkdir()
    wf_dir.mkdir(parents=True)
    (cfg_dir / "targets.yaml").write_text(
        Path("config/targets.yaml").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    (data_dir / "seen_offers.json").write_text('{"version": 1, "items": {}}', encoding="utf-8")
    (wf_dir / "monitor.yml").write_text("on:\n  schedule:\n    - cron: '*/30 * * * *'\n", encoding="utf-8")

    try:
        app = PromoBotApp(base_dir=tmp_path)
    except tk.TclError as exc:
        pytest.skip(f"Tcl/Tk display unavailable in this environment: {exc}")

    try:
        app.update_idletasks()
        assert app.title() == "Antigravity Promo Bot"
        assert app.sidebar_logo is not None
        assert app.hero_logo is not None
        assert len(app.config_data.rules) >= 6
        assert len(app.config_data.sources) >= 6

        for view_name in ("Rules", "Sources", "History", "Parameters", "Settings", "Dashboard"):
            app.select_view(view_name)
            app.update_idletasks()
            assert app._active_view == view_name

        app.show_toast("Smoke toast test", kind="success")
        updated = BotParameters(search_interval_minutes=20, max_alerts_per_run=8, retention_days=10)
        app.save_parameters_and_apply(updated)

        assert load_parameters(tmp_path).search_interval_minutes == 20
        assert app.config_data.settings.max_alerts_per_run == 8
        assert "*/20 * * * *" in (wf_dir / "monitor.yml").read_text(encoding="utf-8")
        assert "20m" in app.dashboard_tab.auto_switch.cget("text")
    finally:
        app.destroy()
