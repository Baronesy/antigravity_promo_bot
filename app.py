"""Atalho raiz para abrir a interface gráfica do Bot Monitor de Promoções."""

from pathlib import Path
from promo_bot.gui.app import launch_gui

if __name__ == "__main__":
    launch_gui(base_dir=Path(__file__).resolve().parent)
