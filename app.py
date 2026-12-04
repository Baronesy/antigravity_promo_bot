"""Root launcher script for the Promo Monitor Bot desktop GUI."""

from pathlib import Path
from promo_bot.gui.app import launch_gui

if __name__ == "__main__":
    launch_gui(base_dir=Path(__file__).resolve().parent)
