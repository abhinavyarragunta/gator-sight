"""Font loading and family constants for GatorSight UI and game screens."""

import os
import pyglet

FONTS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "assets",
    "fonts",
)

DISPLAY_FONT = "Chakra Petch"
UI_FONT = "Atkinson Hyperlegible"


def load_fonts():
    """Register bundled static TTF fonts with Pyglet so no OS install is needed."""
    if not os.path.isdir(FONTS_DIR):
        return
    for filename in sorted(os.listdir(FONTS_DIR)):
        if filename.lower().endswith(".ttf"):
            pyglet.font.add_file(os.path.join(FONTS_DIR, filename))


load_fonts()
