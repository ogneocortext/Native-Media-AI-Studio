"""Shared character infrastructure (style-agnostic).

house_rig / skin_weights / idle_clip / inspect_glb / render_qa are the
rig, skinning, and QA plumbing every style builder reuses. Style-
specific builders live under ``styles/<style>/`` — see
``styles/__init__.py`` for the layout contract.
"""
