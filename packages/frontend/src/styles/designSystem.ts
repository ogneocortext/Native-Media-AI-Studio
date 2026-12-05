/**
 * Shared design system for Native Media AI Studio
 * Import these constants to ensure consistent styling across all pages.
 *
 * All classes use CSS design tokens (OKLCH + light-dark) so they adapt to
 * both light and dark themes. Classes prefixed with `viz-` use the
 * glassmorphism 2.0 system from components.css / visualizer-chrome.css.
 *
 * Usage:
 *   import { DS } from "../../styles/designSystem";
 *   <div className={DS.card}>...</div>
 */

export const DS = {
  // Layout
  page: "max-w-6xl mx-auto p-6 space-y-6",
  pageNarrow: "max-w-4xl mx-auto p-6 space-y-6",
  pageWide: "max-w-7xl mx-auto p-6 space-y-6",
  // Data-dense pages on large monitors (owner's curved ultrawide): fluid to
  // 1680px so analysis grids and chart panels use the screen instead of a
  // laptop-width center strip. Opt-in per page; DS.page stays the default.
  pageFull: "w-full max-w-[1680px] mx-auto p-6 space-y-6",
  section: "space-y-4",
  grid2: "grid grid-cols-1 md:grid-cols-2 gap-4",
  grid3: "grid grid-cols-1 md:grid-cols-3 gap-4",
  grid4: "grid grid-cols-2 md:grid-cols-4 gap-4",
  gridMainSidebar: "grid grid-cols-1 lg:grid-cols-3 gap-6",
  gridChat: "grid grid-cols-1 lg:grid-cols-3 gap-6",
  flexBetween: "flex items-center justify-between",
  flexCenter: "flex items-center gap-2",
  flexWrap: "flex flex-wrap gap-2",

  // Cards — adaptive (theme-aware) surfaces using CSS tokens
  card: "viz-glass rounded-xl p-4",
  cardTight: "viz-glass rounded-xl p-3",
  cardHighlight: "viz-glass viz-glass-accent rounded-xl p-4 border border-[var(--viz-glass-border-accent)]",
  cardGradient:
    "rounded-xl border border-[var(--viz-glass-border-accent)] bg-gradient-to-br from-[var(--color-primary)]/10 via-transparent to-[var(--color-accent)]/10 p-4",
  cardError:
    "p-4 border border-[var(--color-danger)]/30 rounded-xl flex items-center gap-3 text-[var(--color-error-text)] bg-[var(--color-danger)]/10",
  cardWarning:
    "flex gap-2 text-sm text-[var(--color-muted)] border border-[var(--color-warning)]/20 rounded-xl p-3 bg-[var(--color-warning)]/5",
  cardSuccess: "p-4 border border-[var(--color-success)]/30 rounded-lg bg-[var(--color-success)]/20",

  // Glass card variants (stronger backdrop-filter)
  cardGlass: "viz-glass-raised rounded-[var(--radius-lg)] p-4",
  cardGlassAccent: "viz-glass-accent rounded-[var(--radius-lg)] p-4",

  // Bento grid
  bento: "viz-bento",
  bentoCard: "viz-bento-card",
  bentoCardAccent: "viz-bento-card--accent",
  bentoCardWide: "viz-bento-card--wide",
  bentoCardTall: "viz-bento-card--tall",

  // Headers — text-foreground adapts to theme
  pageTitle: "text-2xl font-bold text-[var(--color-foreground)] flex items-center gap-2",
  pageSubtitle: "text-sm text-[var(--color-muted)] mt-1",
  sectionTitle: "text-sm font-bold text-[var(--color-foreground)] flex items-center gap-2",
  cardTitle: "text-lg font-bold text-[var(--color-foreground)] flex items-center gap-2",

  // Text
  textXs: "text-xs text-[var(--color-muted)]",
  textSm: "text-sm text-[var(--color-muted)]",
  textSmWhite: "text-sm text-[var(--color-foreground)]",
  textSmMedium: "text-sm font-medium text-[var(--text-secondary)]",
  textBold: "text-sm font-bold text-[var(--color-foreground)]",
  textBoldLg: "text-lg font-bold text-[var(--color-foreground)]",
  textBoldXl: "text-xl font-bold text-[var(--color-foreground)]",
  textBold2xl: "text-2xl font-bold text-[var(--color-foreground)]",
  textMute: "text-xs text-[var(--color-muted)]",
  textMuteSm: "text-xs text-[var(--color-muted)]",
  textLabel: "text-xs text-[var(--color-muted)]",
  textLabelSm: "text-[11px] text-[var(--color-muted)]",

  // Accent colors
  accentViolet: "text-[var(--color-primary)]",
  accentSky: "text-[var(--color-cyan)]",
  accentEmerald: "text-[var(--color-success)]",
  accentRed: "text-[var(--color-danger)]",
  accentAmber: "text-[var(--color-warning)]",
  accentGreen: "text-[var(--color-success)]",
  accentPurple: "text-[var(--color-accent)]",

  // Stats
  statCard: "viz-glass rounded-xl p-3 border border-[var(--viz-glass-border-subtle)] text-center",
  statLabel: "text-xs text-[var(--color-muted)]",
  statValue: "text-xl font-bold text-[var(--color-foreground)]",
  statSub: "text-xs text-[var(--color-muted)]",

  // Buttons — glassmorphism 2.0, all token-based
  btnPrimary:
    "viz-interactive viz-glass-accent px-4 py-2 rounded-[var(--radius-md)] text-sm font-semibold flex items-center gap-2 text-[var(--color-text-inverse)]",
  btnPrimarySm:
    "viz-interactive viz-glass-accent px-3 py-1.5 rounded-[var(--radius-sm)] text-sm font-medium flex items-center gap-2 text-[var(--color-text-inverse)]",
  btnSecondary:
    "viz-interactive viz-glass px-4 py-2 rounded-[var(--radius-md)] text-sm font-medium flex items-center gap-2 text-[var(--color-foreground)]",
  btnSecondarySm:
    "viz-interactive viz-glass px-3 py-1.5 rounded-[var(--radius-sm)] text-sm font-medium flex items-center gap-2 text-[var(--color-foreground)]",
  btnGhost: "viz-interactive p-1.5 rounded-[var(--radius-md)] text-[var(--text-secondary)] hover:bg-[color-mix(in_oklch,var(--color-foreground)_5%,_transparent)]",
  btnGhostSm: "viz-interactive p-1 rounded-[var(--radius-sm)] text-[var(--text-secondary)] hover:bg-[color-mix(in_oklch,var(--color-foreground)_5%,_transparent)]",
  btnFull:
    "w-full py-3 viz-interactive viz-glass-accent rounded-[var(--radius-md)] text-white font-medium flex items-center justify-center gap-2",
  btnDisabled:
    "viz-interactive viz-glass disabled:opacity-60 disabled:cursor-not-allowed",

  // Inputs
  input:
    "w-full px-3 py-2 bg-[var(--bg-primary)] border border-[var(--border-color)] rounded-[var(--radius-md)] text-[var(--color-foreground)] focus:border-[var(--color-primary)] focus:outline-none focus:ring-1 focus:ring-[var(--color-primary)]/30",
  inputSm: "px-2 py-1 bg-[var(--bg-primary)] border border-[var(--border-color)] rounded-[var(--radius-sm)] text-[var(--color-foreground)] text-sm focus:border-[var(--color-primary)] focus:outline-none focus:ring-1 focus:ring-[var(--color-primary)]/30",
  textarea:
    "w-full px-3 py-2 bg-[var(--bg-primary)] border border-[var(--border-color)] rounded-[var(--radius-md)] text-[var(--color-foreground)] resize-none focus:border-[var(--color-primary)] focus:outline-none focus:ring-1 focus:ring-[var(--color-primary)]/30",
  select:
    "w-full px-3 py-2 bg-[var(--bg-elevated)] border border-[var(--border-color)] rounded-[var(--radius-md)] text-[var(--color-foreground)] focus:border-[var(--color-primary)] focus:outline-none focus:ring-1 focus:ring-[var(--color-primary)]/30",
  selectSm: "px-2 py-1 bg-[var(--bg-elevated)] border border-[var(--border-color)] rounded-[var(--radius-sm)] text-[var(--color-foreground)] text-sm focus:border-[var(--color-primary)] focus:outline-none focus:ring-1 focus:ring-[var(--color-primary)]/30",
  range: "w-full accent-[var(--color-primary)]",

  // Badges
  badge:
    "viz-badge text-xs px-2 py-0.5 rounded-full border-[var(--viz-glass-border)] text-[var(--viz-glass-text-1)]",
  badgeGreen:
    "viz-badge--accent text-xs px-2 py-0.5 rounded-full text-[var(--color-success)]",
  badgeRed:
    "viz-badge--accent text-xs px-2 py-0.5 rounded-full text-[var(--color-danger)]",
  badgeAmber:
    "viz-badge--accent text-xs px-2 py-0.5 rounded-full text-[var(--color-warning)]",
  badgeBlue:
    "viz-badge--accent text-xs px-2 py-0.5 rounded-full text-[var(--color-primary)]",
  badgePurple:
    "viz-badge--accent-2 text-xs px-2 py-0.5 rounded-full text-[var(--color-accent)]",

  // Upload
  uploadZone: "relative border-2 border-dashed rounded-xl p-8 text-center transition-colors",
  uploadZoneActive: "border-[var(--color-primary)] bg-[color-mix(in_oklch,var(--color-primary)_10%,_transparent)]",
  uploadZoneIdle: "border-[var(--border-color)] hover:border-[var(--color-primary)]/50",

  // Misc
  divider: "border-b border-[var(--border-color)]",
  iconBtn: "viz-interactive p-1.5 rounded-[var(--radius-md)] text-[var(--text-secondary)] hover:bg-[color-mix(in_oklch,var(--color-foreground)_8%,_transparent)]",
  iconBtnSm: "viz-interactive p-1 rounded-[var(--radius-sm)] text-[var(--text-secondary)] hover:bg-[color-mix(in_oklch,var(--color-foreground)_8%,_transparent)]",
  loading: "animate-spin",
  pulse: "animate-pulse",
  truncate: "truncate",
  mono: "font-mono text-xs text-[var(--color-muted)]",
  link: "text-[var(--color-primary)] hover:underline",

  // Preset cards (visualizer-style)
  presetCard: "viz-preset-card",
  presetCardActive: "viz-preset-card active",
  presetCardPreview: "viz-preset-card-preview",
  presetCardTitle: "viz-preset-card-title",
  presetCardDesc: "viz-preset-card-desc",
} as const;

// Section color map for song structures — token-based, adapts to theme
export const SECTION_COLORS: Record<string, string> = {
  intro: "bg-[var(--color-primary)]/20 border border-[var(--color-primary)]/40",
  verse: "bg-[var(--color-success)]/20 border border-[var(--color-success)]/40",
  chorus: "bg-[var(--color-accent)]/20 border border-[var(--color-accent)]/40",
  bridge: "bg-[var(--color-warning)]/20 border border-[var(--color-warning)]/40",
  outro: "bg-[var(--color-danger)]/20 border border-[var(--color-danger)]/40",
  full: "bg-[var(--color-muted)]/20 border border-[var(--color-muted)]/40",
};

// Energy level colors — token-based
export const ENERGY_COLORS = {
  high: "text-[var(--color-danger)]",
  medium: "text-[var(--color-warning)]",
  low: "text-[var(--color-success)]",
} as const;
