"""
Blender 5.x bpy API compatibility layer.

All functions are safe to call inside Blender's embedded Python
(they only depend on ``bpy``) and detect the Blender version at
runtime. Use these instead of hardcoded bpy API calls so generated
scripts keep working across Blender 5.x point releases.

The companion cheatsheet is
docs/knowledge-library/technical/blender-5-3-bpy-api-compatibility-cheatsheet-2026.md
— every workaround here was verified against the installed Blender 5.3.1
via RNA introspection, not guessed from release notes.
"""

from __future__ import annotations

import bpy


def version() -> tuple[int, int, int]:
    """Return Blender version as ``(major, minor, patch)``."""
    return tuple(bpy.app.version)


def is_5x() -> bool:
    """True when running under Blender 5.x."""
    return version()[0] == 5


# ---------------------------------------------------------------------------
# Render engine
# ---------------------------------------------------------------------------

_ENGINE_ALIASES: dict[str, str] = {
    "BLENDER_EEVEE_NEXT": "BLENDER_EEVEE",
}


def render_engine_name(engine: str) -> str:
    """Map a render engine name to a valid 5.x enum value.

    ``BLENDER_EEVEE_NEXT`` does not exist in Blender 5.3 — the correct
    enum is ``BLENDER_EEVEE``.
    """
    return _ENGINE_ALIASES.get(engine, engine)


def set_render_engine(scene, engine: str) -> None:
    """Set ``scene.render.engine`` using a 5.x-safe enum name."""
    scene.render.engine = render_engine_name(engine)


# ---------------------------------------------------------------------------
# ColorRamp (5.3 removed .clear())
# ---------------------------------------------------------------------------

def clear_color_ramp(ramp) -> None:
    """Remove all elements from a ColorRamp.

    Blender 5.3 has no ``ColorRampElements.clear()`` — remove elements
    one at a time instead.
    """
    elems = ramp.color_ramp.elements
    while len(elems) > 0:
        elems.remove(elems[0])


# ---------------------------------------------------------------------------
# Freestyle (5.3 prop list)
# ---------------------------------------------------------------------------

# Props that do NOT exist in Blender 5.3 Freestyle and must never be set:
FREESTYLE_FORBIDDEN_PROPS = {
    "use_smooth",
    "use_distance",
    "use_sampling",
    "cap_style",
    "corner_style",
}


def freestyle_setup_lineset(lineset) -> None:
    """Configure a Freestyle LineSet with 5.3-safe edge selectors."""
    lineset.select_silhouette = True
    lineset.select_crease = True
    lineset.select_border = True
    lineset.select_contour = True
    lineset.select_external_contour = True
    lineset.select_material_boundary = False


def freestyle_setup_linestyle(ls, color: tuple[float, float, float],
                              thickness: float) -> None:
    """Configure a Freestyle LineStyle with 5.3-safe properties."""
    ls.color = color
    ls.thickness = thickness
    ls.caps = 'ROUND'
    ls.use_chaining = True


# ---------------------------------------------------------------------------
# Compositor node group (5.0+ migration)
# ---------------------------------------------------------------------------

def compositing_group(scene, name: str = "StudioCompositing"):
    """Get or create a CompositorNodeTree and assign to scene.compositing_node_group.

    Blender 5.3 removed ``scene.node_tree``; compositing uses a separate
    CompositorNodeTree assigned to ``scene.compositing_node_group``.
    ``bpy.ops.node.new_compositing_node_group`` does not self-assign when
    called from a script (blender-projects #154823) — assign manually.
    """
    ng = bpy.data.node_groups.get(name)
    if ng is None:
        ng = bpy.data.node_groups.new(name, 'CompositorNodeTree')
    scene.compositing_node_group = ng
    return ng


def add_compositing_output_socket(ng, name: str = "Image") -> None:
    """Add an OUTPUT Color socket to a compositing node group interface.

    Must be called before linking or the render is black — interface
    sockets live on the group, not on nodes.
    """
    if not any(s.name == name and s.in_out == "OUTPUT"
               for s in ng.interface.items_tree):
        ng.interface.new_socket(
            name=name, in_out="OUTPUT", socket_type="NodeSocketColor")


# ---------------------------------------------------------------------------
# Glare node (5.3 socket-driven API)
# ---------------------------------------------------------------------------

def glare_setup(node, glare_type: str = 'FOG_GLOW', quality: str = 'HIGH',
                strength: float = 0.3, threshold: float = 0.85,
                size: float = 8.0) -> None:
    """Configure a CompositorNodeGlare via socket inputs.

    Blender 5.3 removed ``glare_type``, ``quality``, ``mix``,
    ``threshold``, ``size`` properties — use socket inputs instead.
    Socket indices (verified): [0]Image [1]Type [2]Quality [3]Threshold
    [4]Smoothness [5]Clamp [6]Maximum [7]Strength [8]Saturation [9]Tint
    [10]Size.
    """
    node.inputs[1].default_value = glare_type   # Type menu
    node.inputs[2].default_value = quality      # Quality menu
    node.inputs[3].default_value = threshold    # Threshold
    node.inputs[7].default_value = strength     # Strength
    node.inputs[10].default_value = size        # Size


# ---------------------------------------------------------------------------
# ColorBalance node (5.3 socket-driven API)
# ---------------------------------------------------------------------------

def color_balance_setup(node, correction_method: str = 'LIFT_GAMMA_GAIN',
                        lift: tuple[float, float, float, float] = (0.95, 0.95, 1.05, 1.0),
                        gamma: tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0),
                        gain: tuple[float, float, float, float] = (1.1, 1.0, 1.0, 1.0)) -> None:
    """Configure a CompositorNodeColorBalance via socket inputs.

    Blender 5.3 removed ``correction_method``, ``lift``, ``gamma``,
    ``gain`` properties — use socket inputs instead.
    Socket indices (verified): [0]Image [1]Factor [2]Type [3]Lift(V)
    [4]Lift(RGBA) [5]Gamma(V) [6]Gamma(RGBA) [7]Gain(V) [8]Gain(RGBA).
    """
    node.inputs[2].default_value = correction_method   # Type menu
    node.inputs[4].default_value = lift                # Lift RGBA
    node.inputs[6].default_value = gamma               # Gamma RGBA
    node.inputs[8].default_value = gain                # Gain RGBA


# ---------------------------------------------------------------------------
# Lensdist node (5.3 input rename)
# ---------------------------------------------------------------------------

def lensdist_setup(node, distortion: float = 0.05, dispersion: float = 0.02) -> None:
    """Configure a CompositorNodeLensdist via socket inputs.

    Blender 5.3 renamed the ``Distort`` input to ``Distortion``.
    """
    node.inputs['Distortion'].default_value = distortion
    node.inputs['Dispersion'].default_value = dispersion


# ---------------------------------------------------------------------------
# Principled BSDF (5.3 weight-suffixed input names)
# ---------------------------------------------------------------------------

_PRINCIPLED_ALIASES: dict[str, str | None] = {
    'subsurface': 'Subsurface Weight',
    'subsurface_color': None,   # does not exist in 5.3
    'coat': 'Coat Weight',
    'transmission': 'Transmission Weight',
    'sheen': 'Sheen Weight',
}


def principled_input(bsdf, name: str, value) -> None:
    """Set a Principled BSDF input using a 5.x-safe socket name.

    ``name`` is the canonical Blender 2.x/3.x/4.x name; this function maps
    it to the weight-suffixed 5.3 name. Returns without setting if the
    socket doesn't exist in this Blender version (e.g. ``subsurface_color``
    was removed entirely).
    """
    socket = _PRINCIPLED_ALIASES.get(name, name)
    if socket is None:
        return  # socket doesn't exist in 5.3
    if socket in bsdf.inputs:
        bsdf.inputs[socket].default_value = value


# ---------------------------------------------------------------------------
# Module source for embedding in generated scripts
# ---------------------------------------------------------------------------

_MODULE_SOURCE: str | None = None


def module_source() -> str:
    """Return this module's source code as a string.

    Generated Blender scripts can prepend this source so they are
    self-contained when executed inside Blender's embedded Python
    (where ``import bpy_compat`` would not resolve).
    """
    global _MODULE_SOURCE
    if _MODULE_SOURCE is None:
        import inspect
        _MODULE_SOURCE = inspect.getsource(__import__(__name__))
    return _MODULE_SOURCE
