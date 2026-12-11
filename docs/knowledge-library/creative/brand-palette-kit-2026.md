---
tags:
  - creative
aliases:
  - Brand Palette Kit
cssclasses:
  - creative-guide
date: 2026-12-11
type: concept
---

> [!info] Purpose
> The single palette every Studio artifact pulls from — docs, ebooks, channel graphics, covers — so theming stays consistent because it comes from one page. Lineage: the violet/cyan/magenta neon of the visualizer work, on a warm-paper reading base. Every text pairing below was measured, not eyeballed (WCAG contrast ratios).

---

## Core tokens

| Token | Hex | Role |
|---|---|---|
| Paper | `#FBFAF7` | Reading background (light surfaces) |
| Ink | `#1F2430` | Body text; dark-surface base variant `#12141F` |
| Ink Soft | `#454C5C` | Secondary text, captions |
| Violet Deep | `#3A2270` | Headings, table headers, primary structure |
| Violet | `#5533A8` | Links, H2 headings, structural accents |
| Violet Tint | `#F1EDFB` | Callouts, inline-code background |
| Cyan | `#22D3EE` | Glow accent: rules, code-block edge, dark-surface highlights |
| Magenta | `#E14E8A` | Secondary accent, decoration and large elements only |
| Console BG | `#131826` | Code blocks, dark panels |
| Console FG | `#E9EDF6` | Text on Console BG |
| Rule | `#D9D3EC` | Hairlines, table borders on Paper |

## Measured contrast (all pass)

- Ink on Paper — **14.9:1** (body text)
- Violet Deep on Paper — **12.2:1** (headings)
- Violet on Paper — **8.3:1** (links)
- Console FG on Console BG — **15.1:1** (code)
- White on Violet Deep — **12.8:1** (table headers)
- Cyan on Ink `#12141F` — **10.1:1** (dark surfaces)
- Magenta on Paper — 3.6:1 → **decoration/large only, never body text**

## Usage rules

1. Paper + Ink is the default reading combination. Long-form text never sits on a saturated color.
2. Violet carries structure (headings, links, headers). Cyan and Magenta carry *energy* (rules, glows, waveforms, cover art) — accents, never paragraphs.
3. On dark surfaces, Cyan is the primary highlight and Magenta the secondary; text is Console FG or white.
4. One gradient is allowed: Violet → Cyan → Magenta, horizontal, for rules, ornaments, and cover art.
5. Code is always the Console pairing, on any surface.

## Typography pairing

- Headings/UI: Avenir Next / Segoe UI / Helvetica Neue (sans)
- Body: Iowan Old Style / Palatino / Georgia (serif) for long reading; the sans stack for dashboards and UI surfaces
- Mono: SF Mono / Cascadia Code / Consolas

## Standing

First applied to the Knowledge Library ebook (2026-11-06): cover art, stylesheet, and chapter ornament all built from these tokens. Adopt, adjust, or rename tokens deliberately — the kit's value is that every artifact pulls from this one page. Character and plate work uses a tighter five-token subset; see the plate criteria article in this category.
