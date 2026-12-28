# 📚 Knowledge Library

> [!info] AI-First Knowledge Base
> This library is designed for both human creators and AI agents to produce compelling music videos for YouTube.

## Quick Start

### For Humans (Obsidian)

1. Download [Obsidian](https://obsidian.md)
2. Open this folder as a vault: `docs/knowledge-library/`
3. Start with index.md for navigation
4. Use Graph View to visualize connections

### For AI Agents

1. Read `index.md` for the full structure
2. All documents are plain markdown with YAML frontmatter
3. Use wiki-links for cross-references
4. Return to update knowledge as new techniques are discovered

When adding a document, follow `tagging-guide.md`: give it a primary category as
the **first** tag, then 2-4 cross-cutting tags from the tables there. Run
`python tools/validation/validate-knowledge-tags.py` before committing - a pre-commit hook
does this for you once `bash scripts/install-git-hooks.sh` has been run (see D10
in the decision log; there is no CI for this repo). Note: the hook installer is
a `sh` script — the one sanctioned exception to the pwsh-only shell rule, since
Git for Windows runs hooks through its bundled `sh` regardless.

## Vault Structure

```
knowledge-library/
├── .obsidian/              ← Obsidian configuration (gitignored)
├── index.md                ← Start here
├── tagging-guide.md        ← Hierarchical tagging system (2026-09-29)
├── knowledge-tracker.md   ← Tag migration record (2026-09-29)
├── README.md               ← This file
├── log.md / _schema.md     ← Change log / frontmatter schema
├── production/             ← 🎬 Production Pipeline docs
├── technical/              ← 🛠️ Technical Implementation docs
├── platform/               ← 🎮 MCP & Platform Integrations docs
├── creative/               ← 🎨 Creative & Visual docs
├── performance/            ← ⚙️ Performance & Hardware docs
├── ai/                     ← 🤖 AI & ML docs
├── research/               ← 📊 Research & Reference docs
├── benchmarks/             ← Benchmark data files (JSON)
├── blender-api-grounding/  ← External bpy API reference (own schema)
├── *.json                  ← Machine-readable companions — tools read
│                             these at fixed root paths; do not move
└── Knowledge Graph.canvas  ← Visual overview
```

### Organization (2026-12-10)

Content documents live in **physical subdirectories matching their primary
tag** — the same 7 categories `index.md` groups by:

1. **production/** — Production Pipeline (26 docs)
2. **technical/** — Technical Implementation (66 docs)
3. **platform/** — MCP & Platform Integrations (16 docs)
4. **creative/** — Creative & Visual (28 docs)
5. **performance/** — Performance & Hardware (12 docs)
6. **ai/** — AI & ML (31 docs)
7. **research/** — Research & Reference (27 docs)

Wiki-links (`[[name]]`) resolve by basename, so links survive the layout.
Path references use `docs/knowledge-library/<category>/<name>.md`.

See tagging-guide.md for the hierarchical tagging system.

## Key Features

- **YAML Frontmatter** — Tags, aliases, dates for machine readability
- **Wiki-Links** — `[[document-name]]` for cross-referencing
- **Callouts** — `> [!tip]`, `> [!warning]`, `> [!info]` for visual emphasis
- **Mermaid Diagrams** — Flowcharts and graphs
- **Canvas** — Visual knowledge graph

## Maintenance

This library is a living document. Update when:

- New features are added to the pipeline
- New models or tools are integrated
- YouTube platform requirements change
- New research on AI music video production emerges

### Tagging System (2026-09-29)

The library now uses a hierarchical tagging system. See tagging-guide.md for:

- Primary category tags (`#production/*`, `#technical/*`, etc.)
- Cross-cutting tags (`#platform-youtube`, `#hardware-8gb`, etc.)
- Tagging rules and examples
- Migration checklist for existing documents

---

_Part of the Native Media AI Studio_
