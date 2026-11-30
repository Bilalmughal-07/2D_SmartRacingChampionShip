"""Visual design tokens for the Arcade front end.

Palette: "Midnight Circuit" — a dark-first, layered-surface theme with one
primary neon accent (cyan) and a small set of semantic accents.  Choices:

* Dark-first with three surface levels (background → surface → raised) plus
  a border tone, so panels separate clearly instead of looking flat.
* One primary accent (cyan) for focus, selection and the main call to
  action; emerald for "go/confirm"; amber, violet and rose are used as soft
  tints for warnings, nitro/shortcuts and danger, so screens do not turn
  into a rainbow of saturated buttons.
* Text colours keep at least ~7:1 contrast on the surfaces (WCAG AAA for
  body text); state is never shown by colour alone (blocked roads also get
  an X marker, shortcuts are dashed, buttons carry text labels).

The original constant names are kept so every view picks up the palette.
"""

from __future__ import annotations

import arcade

# -- surfaces (dark → light) -------------------------------------------------
NAVY = (9, 13, 24)  # app background            #090D18
PANEL_DARK = (16, 22, 38)  # panel / card surface  #101626
PANEL = (24, 32, 52)  # raised surface / hover          #182034
RAISED = (32, 42, 66)  # inputs, table rows, tracks      #20 2A 42
BORDER = (44, 57, 86)  # hairline borders                #2C3956
BORDER_STRONG = (66, 84, 122)  # focused / emphasised borders
HEADER = (12, 18, 32)  # top bar

# -- text ---------------------------------------------------------------------
WHITE = (236, 241, 248)  # primary text   #ECF1F8
MUTED = (148, 163, 190)  # secondary text #94A3BE
FAINT = (96, 112, 140)  # captions / disabled

# -- accents ------------------------------------------------------------------
CYAN = (34, 211, 238)  # primary   #22D3EE
EMERALD = (52, 211, 153)  # success   #34D399
AMBER = (251, 191, 36)  # warning / checkpoints #FBBF24
CORAL = (251, 113, 133)  # danger / blocked      #FB7185
PURPLE = (167, 139, 250)  # nitro / shortcuts   #A78BFA
PINK = (244, 114, 182)  # extra series colour #F472B6

FONT = ("Segoe UI Semibold", "Segoe UI", "Aptos Display", "Arial")
FONT_BODY = ("Segoe UI", "Aptos", "Arial")

_SOFT_ACCENTS = {AMBER, PURPLE, CORAL}
_SOLID_ACCENTS = {CYAN, EMERALD}


def rgba(color: tuple[int, ...], alpha: int = 255) -> tuple[int, int, int, int]:
    return (*color[:3], alpha)


def mix(a: tuple[int, ...], b: tuple[int, ...], t: float) -> tuple[int, int, int]:
    """Linear blend: t=0 gives ``a``, t=1 gives ``b``."""
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))  # type: ignore[return-value]


def lighten(color: tuple[int, ...], t: float = 0.18) -> tuple[int, int, int]:
    return mix(color, (255, 255, 255), t)


def _is_dark(color: tuple[int, ...]) -> bool:
    r, g, b = color[:3]
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) < 70


def _style(font_size, text, bg, border, border_width=1):
    return arcade.gui.UIFlatButton.UIStyle(
        font_size=font_size,
        font_name=FONT,
        font_color=rgba(text),
        bg=rgba(bg),
        border=rgba(border),
        border_width=border_width,
    )


def button_style(
    fill: tuple[int, int, int],
    text: tuple[int, int, int] = NAVY,
    border: tuple[int, int, int] | None = None,
    font_size: int = 15,
) -> dict:
    """Return the Arcade 3.x UIFlatButton style map for one button.

    Callers keep passing a fill colour; the theme maps it to a variant:

    * cyan / emerald fill → **solid** button (primary action or selected tab)
    * amber / violet / rose fill → **soft** button (tinted surface, accent
      border and accent text) — visible but calmer than a solid fill
    * any dark fill → **ghost** button (surface fill, hairline border that
      lights up in the accent colour on hover)
    """

    fill = tuple(fill[:3])  # type: ignore[assignment]
    accent = tuple((border or fill)[:3])
    if fill in _SOLID_ACCENTS:
        normal = _style(font_size, NAVY, fill, fill)
        hover = _style(font_size, NAVY, lighten(fill, 0.22), WHITE, 2)
        press = _style(font_size, NAVY, mix(fill, NAVY, 0.15), WHITE, 2)
    elif fill in _SOFT_ACCENTS:
        tint = mix(PANEL_DARK, fill, 0.20)
        normal = _style(font_size, lighten(fill, 0.25), tint, mix(fill, PANEL_DARK, 0.25))
        hover = _style(font_size, WHITE, mix(PANEL_DARK, fill, 0.34), fill, 2)
        press = _style(font_size, NAVY, fill, fill, 2)
    else:
        if _is_dark(accent):
            accent = CYAN
        base_text = text if not _is_dark(text) else WHITE
        normal = _style(font_size, base_text, PANEL_DARK if _is_dark(fill) else fill, mix(BORDER, accent, 0.35))
        hover = _style(font_size, WHITE, PANEL, accent, 2)
        press = _style(font_size, NAVY, accent, accent, 2)
    disabled = _style(font_size, FAINT, (20, 26, 40), (36, 46, 68))
    return {"normal": normal, "hover": hover, "press": press, "disabled": disabled}


def fit_font_size(label: str, width: float, preferred: int, minimum: int = 9) -> int:
    """Largest font size (≤ preferred) whose label fits inside ``width``.

    Uses an average glyph width of ~0.62 em for uppercase-heavy UI labels.
    """
    size = preferred
    usable = max(10.0, width - 18)
    while size > minimum and len(label) * size * 0.62 > usable:
        size -= 1
    return size


def draw_card(
    x: float,
    y: float,
    width: float,
    height: float,
    alpha: int = 240,
    accent: tuple[int, int, int] | None = None,
) -> None:
    """Raised card: soft drop shadow, surface fill, hairline border and an
    optional accent strip along the top edge."""
    arcade.draw_lbwh_rectangle_filled(x + 3, y - 4, width, height, (0, 0, 0, 70))
    arcade.draw_lbwh_rectangle_filled(x, y, width, height, rgba(PANEL_DARK, alpha))
    arcade.draw_lbwh_rectangle_filled(x, y + height - 1, width, 1, rgba(lighten(PANEL_DARK, 0.10), alpha))
    arcade.draw_lbwh_rectangle_outline(x, y, width, height, rgba(BORDER), 1)
    if accent is not None:
        arcade.draw_lbwh_rectangle_filled(x, y + height - 3, width, 3, rgba(accent))


def draw_header_bar(width: float, height: float, bar_height: float = 74) -> None:
    """Top app bar with a subtle vertical fade and a thin accent rule."""
    top = height - bar_height
    steps = 6
    for index in range(steps):
        band = bar_height / steps
        shade = mix(HEADER, PANEL_DARK, index / (steps - 1))
        arcade.draw_lbwh_rectangle_filled(0, top + index * band, width, band + 1, shade)
    arcade.draw_lbwh_rectangle_filled(0, top - 2, width, 2, rgba(CYAN, 210))
    arcade.draw_lbwh_rectangle_filled(0, top - 6, width, 4, rgba(CYAN, 28))


def draw_backdrop(width: float, height: float) -> None:
    """App background with a faint blueprint grid for depth."""
    arcade.draw_lbwh_rectangle_filled(0, 0, width, height, NAVY)
    grid = rgba(BORDER, 26)
    step = 48
    for gx in range(0, int(width) + step, step):
        arcade.draw_line(gx, 0, gx, height, grid, 1)
    for gy in range(0, int(height) + step, step):
        arcade.draw_line(0, gy, width, gy, grid, 1)


def draw_backdrop_region(x: float, y: float, width: float, height: float) -> None:
    """Repaint the backdrop (including its global grid) inside one region.

    Used to mask world drawing that spills outside a map viewport without
    relying on GL scissoring, which behaves differently on high-DPI displays.
    """
    if width <= 0 or height <= 0:
        return
    arcade.draw_lbwh_rectangle_filled(x, y, width, height, NAVY)
    grid = rgba(BORDER, 26)
    step = 48
    for gx in range(int(x // step) * step, int(x + width) + 1, step):
        if x <= gx <= x + width:
            arcade.draw_line(gx, y, gx, y + height, grid, 1)
    for gy in range(int(y // step) * step, int(y + height) + 1, step):
        if y <= gy <= y + height:
            arcade.draw_line(x, gy, x + width, gy, grid, 1)


# Map surfaces per circuit theme: deep, desaturated tints so roads and
# markers (bright) stay the focus.
MAP_SURFACE = {
    "emerald": (14, 46, 40),
    "canyon": (54, 36, 26),
    "metro": (20, 30, 56),
}
MAP_SURFACE_DEFAULT = (20, 30, 46)
ROAD = (52, 62, 82)
ROAD_EDGE = (110, 126, 152)
