"""anime_cel palette registry — the material contract as data.

Cel-shaded character builds key their materials by base-color hex: the
runtime (VisualizerCharacter toon swap, GLB re-imports) matches a material
to a palette entry by color, so the palette IS the contract between the
Blender builder, the exported GLB, and every consumer. This module is
bpy-free on purpose — backend tooling and builders can read it without a
Blender interpreter.

Each material entry:
  hex   — "#RRGGBB" base color; the runtime swap key (derived from `color`)
  color — (r, g, b, a) float RGBA used for bpy Base Color / GLB
          baseColorFactor. Keep these identical to what shipped GLBs
          carry or the hex match breaks.
  role  — semantic slot (hair / cloth / skin / eye / accent / detail) so
          style records and material-character rules can reason about a
          palette without knowing material names.
  emissive / emission_strength — marks materials the runtime should
          render as glow (cyan accents, anime eyes).

To add a character in this style: add a palette under PALETTES keyed by
character id, point the builder at it, and keep material names stable —
the names are what the builder's spawn() calls reference.
"""

PALETTES = {
    "maya_dj": {
        "name": "Maya DJ — purple hair, navy jacket, cyan accents",
        "materials": {
            "hair": {
                "hex": "#5C1A8C",
                "color": (0.36, 0.10, 0.55, 1.0),
                "role": "hair",
            },
            "jacket": {
                "hex": "#0D1224",
                "color": (0.05, 0.07, 0.14, 1.0),
                "role": "cloth",
            },
            "accent": {
                "hex": "#26D9FF",
                "color": (0.15, 0.85, 1.00, 1.0),
                "role": "accent",
                "emissive": True,
                "emission_strength": 2.5,
            },
            "skin": {
                "hex": "#EDB894",
                "color": (0.93, 0.72, 0.58, 1.0),
                "role": "skin",
            },
            "pants": {
                "hex": "#1A1F33",
                "color": (0.10, 0.12, 0.20, 1.0),
                "role": "cloth",
            },
            "boot": {
                "hex": "#0F121C",
                "color": (0.06, 0.07, 0.11, 1.0),
                "role": "cloth",
            },
            "eye": {
                "hex": "#59EBFF",
                "color": (0.35, 0.92, 1.00, 1.0),
                "role": "eye",
                "emissive": True,
                "emission_strength": 2.5,
            },
            "cheek": {
                "hex": "#F28CB3",
                "color": (0.95, 0.55, 0.70, 1.0),
                "role": "detail",
            },
            "brow": {
                "hex": "#38144D",
                "color": (0.22, 0.08, 0.30, 1.0),
                "role": "detail",
            },
            "mouth": {
                "hex": "#732633",
                "color": (0.45, 0.15, 0.20, 1.0),
                "role": "detail",
            },
        },
    },
}

DEFAULT_PALETTE = "maya_dj"


def get_palette(name: str = DEFAULT_PALETTE) -> dict:
    """Return the palette record for `name` (raises KeyError if unknown)."""
    return PALETTES[name]


def material_table(name: str = DEFAULT_PALETTE) -> dict[str, tuple]:
    """Material name -> RGBA float tuple (the old MAT contract)."""
    return {k: v["color"] for k, v in PALETTES[name]["materials"].items()}


def emissive_table(name: str = DEFAULT_PALETTE) -> dict[str, float]:
    """Material name -> emission strength, for emissive-marked entries."""
    return {
        k: v.get("emission_strength", 1.0)
        for k, v in PALETTES[name]["materials"].items()
        if v.get("emissive")
    }


def hex_table(name: str = DEFAULT_PALETTE) -> dict[str, str]:
    """Material name -> "#RRGGBB" — the runtime toon-swap key."""
    return {k: v["hex"] for k, v in PALETTES[name]["materials"].items()}
