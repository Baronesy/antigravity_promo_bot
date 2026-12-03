from pathlib import Path
import tkinter as tk
import pytest

from promo_bot.gui.app import PromoBotApp, parse_csv_keywords, slugify_rule_id


def test_gui_helpers():
    assert parse_csv_keywords(" rtx 4060 , , rtx 4070 ") == ["rtx 4060", "rtx 4070"]
    assert slugify_rule_id("Placas de Vídeo RTX!") == "placas_de_video_rtx"
    assert slugify_rule_id("   ") == "nova_regra"


def test_gui_app_instantiation_smoke(tmp_path: Path):
    # Copia config/targets.yaml e seen_offers.json para tmp_path para não alterar arquivos reais
    cfg_dir = tmp_path / "config"
    data_dir = tmp_path / "data"
    cfg_dir.mkdir()
    data_dir.mkdir()
    (cfg_dir / "targets.yaml").write_text(
        Path("config/targets.yaml").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    (data_dir / "seen_offers.json").write_text('{"version": 1, "items": {}}', encoding="utf-8")

    try:
        app = PromoBotApp(base_dir=tmp_path)
    except tk.TclError as exc:
        pytest.skip(f"Display Tcl/Tk indisponível neste ambiente: {exc}")

    try:
        app.update_idletasks()
        assert app.title() == "Bot Monitor de Promoções"
        assert len(app.config_data.rules) >= 6
        assert len(app.config_data.sources) >= 6
    finally:
        app.destroy()
