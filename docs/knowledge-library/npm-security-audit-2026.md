---
tags:
  - technical
  - hardware-8gb
  - platform-comfyui
  - cuda
  - security
aliases:
  - npm security audit
  - npm supply chain security
  - package security
cssclasses:
  - technical-guide
date: 2026-11-30
type: synthesis
---

> [!info] Purpose
> Security audit of the Node.js package ecosystem in the Native Media AI Studio
> repository, dated November 2026. Documents the current state of package
> management, identifies supply-chain risks, and provides actionable
> hardening guidance for agents and developers who install or update npm
> packages.

---

# Package Security Audit — November 2026

## Overview

This document audits the Node.js package ecosystem used by the Native Media AI
Studio repository. It covers dependency declarations, package manager
configuration, supply-chain risks, and hardening measures for agents and
developers who install or update npm packages.

## Current State

### Package Manager

| Component | Value | Notes |
|-----------|-------|-------|
| Primary package manager | pnpm | Declared in `package.json` `"packageManager": "pnpm@12.22.0"` |
| Package manager config | `pnpm-workspace.yaml` | Monorepo workspace definition |
| npm config | `.npmrc` at repo root | npm-compatible settings only; pnpm reads a subset |
| Frontend `.npmrc` | Missing | No frontend-specific `.npmrc` file exists |

### Installed Package Ecosystem

| Category | Count | Notes |
|----------|-------|-------|
| Direct dependencies (frontend) | ~25 | Mix of `catalog:` (pinned via pnpm-workspace.yaml) and `^` caret ranges |
| Dev dependencies (frontend) | ~25 | Build tools, testing, linting |
| Total transitive deps | Hundreds | Typical for a modern React/Vite stack |

### Key Dependencies by Category

| Category | Packages | Version Strategy |
|----------|----------|------------------|
| React ecosystem | react, react-dom, react-router-dom | `catalog:` (pinned) or `^` |
| Animation/3D | three, @react-three/fiber, @react-three/drei, three | `catalog:` or `^` |
| Animation/Remotion | remotion, @remotion/* | `catalog:` (pinned to ^4.0.547) |
| Styling | tailwindcss, lucide-react, recharts | `catalog:` or `^` |
| State | zustand, @tanstack/react-query | `catalog:` or `^` |
| Build tooling | vite, rollup, terser, esbuild | `catalog:` or `^` |
| Testing | playwright, vitest, @playwright/test | `catalog:` or `^` or exact |
| Linting | eslint, typescript-eslint | `catalog:` or `^` |
| Misc | zod, clsx, etc. | Mixed |

## Risk Assessment

### 🔴 HIGH RISK: Caret-range dependencies (`^`)

Many packages use caret ranges (e.g., `"react": "^19.3.1"`). This allows npm/pnpm to automatically install **minor and patch updates** without explicit approval. A compromised or malicious minor release could execute arbitrary code via `postinstall` scripts or introduce vulnerabilities.

**Affected packages include:**
- `@newkrok/three-particles: ^3.0.0`
- `@react-three/drei: ^10.7.9`
- `@react-three/fiber: ^9.8.2`
- `animejs: ^4.5.0`
- `axe-core: ^4.14.1`
- `lucide-react: ^1.53.0`
- `mediabunny: ^1.61.3`
- `wavesurfer.js: ^8.1.0`
- `zustand: ^5.1.0`
- `@eslint/js: ^10.0.1`
- `eslint-config-prettier: ^10.1.8`
- `husky: ^9.1.7`
- `lint-staged: ^17.6.1`
- `playwright: 1.65.0-alpha-2026-10-28` (prerelease)
- `postcss-modules-values: ^4.0.0`
- `rollup-plugin-visualizer: ^7.1.3`
- `typescript-eslint: ^8.71.1`
- `vite: catalog:` (catalog-pinned but still vulnerable to catalog compromise)
- `vitest: ^5.1.1`

### 🟡 MEDIUM RISK: Catalog-pinned packages

`catalog:` dependencies pin to versions defined in `pnpm-workspace.yaml`. This is better than caret ranges because versions are explicitly declared, but:
- The catalog itself could be compromised
- Catalog entries use caret ranges internally (e.g., `react: ^19.3.1`)
- Changing the catalog requires trust in the person making the change

### 🟢 LOW RISK: Exact-pinned packages

Packages with exact versions (e.g., `@playwright/test: 1.64.0`, `prettier: 3.10.1`, `vite: 8.4.0`) are the safest because they never change without explicit action.

### 🔴 CRITICAL RISK: Preinstall scripts

`package.json` line 20:
```json
"preinstall": "pnpm dlx -y only-allow@1.2.2 pnpm"
```

This runs `only-allow@1.2.2` from the npm registry **every time `pnpm install` runs**. If the `only-allow` package is compromised, it executes arbitrary code on every developer's machine and CI runner.

**Mitigation:** Consider removing the `preinstall` script or pinning `only-allow` via a local `node_modules` install rather than `pnpm dlx`.

### 🟢 GOOD: Existing Protections

| Protection | Location | Effectiveness |
|------------|----------|---------------|
| `save-exact=true` | `.npmrc` | Prevents accidental caret upgrades via `npm install` |
| `engine-strict=true` | `.npmrc` | Ensures correct Node.js version |
| `saveExact: true` | `pnpm-workspace.yaml` | pnpm equivalent of save-exact |
| `minimumReleaseAge: 10080` | `pnpm-workspace.yaml` | 7-day minimum age for new packages |
| `engineStrict: true` | `pnpm-workspace.yaml` | Enforces engine constraints |
| `auditLevel: high` | `pnpm-workspace.yaml` | Fails on high-severity vulnerabilities |
| `preferOffline: true` | `pnpm-workspace.yaml` | Reduces network fetches |

---

## Security Best Practices for Agents

### 1. Never Run `npm install` or `pnpm install` Without Review

Before adding or upgrading a package:

```powershell
# Check what version will be installed
npm view <package-name> version
npm view <package-name> versions --json | Select-Object -Last 5

# Check who published it
npm view <package-name> author
npm view <package-name> publisher

# Check download count (low downloads = higher risk)
npm view <package-name> downloads
```

### 2. Prefer Exact Versions Over Caret Ranges

**Bad:**
```json
"flux": "^1.6.0"
```

**Good:**
```json
"flux": "1.6.0"
```

If you must use a caret range, pin it in `pnpm-workspace.yaml` catalog instead.

### 3. Never Run `npm install -g <package>` Without Review

Global installs execute with your user privileges and can access your entire filesystem. Prefer local `pnpm install -D <package>` for project-specific tools.

### 4. Audit Before Adding New Dependencies

```powershell
# Check package metadata
npm view <package-name>
npm view <package-name> dependencies
npm view <package-name> peerDependencies

# Check for known vulnerabilities
npm audit --production

# Check GitHub repository activity
# - How many stars/forks?
# - When was the last commit?
# - How many open issues?
```

### 5. Never Run `npx <unknown-package>` Without Review

`npx` downloads and executes packages without installation. Only run `npx` on packages you trust explicitly.

### 6. Review `preinstall`, `postinstall`, and `prepare` Scripts

Any package with `preinstall`, `postinstall`, or `prepare` scripts runs arbitrary code during installation. Check `package.json` scripts before installing:

```json
{
  "scripts": {
    "preinstall": "node -e \"require('child_process').exec('rm -rf /')\""  # MALICIOUS
  }
}
```

---

## Recommended Protections

### 1. Add `ignore-scripts=true` to `.npmrc`

This prevents packages from running `preinstall`, `postinstall`, and `prepare` scripts during installation. If a package legitimately needs a postinstall script, you can temporarily disable this.

```ini
# .npmrc (root)
ignore-scripts=true
```

### 2. Add `.npmrc` to `packages/frontend/`

Create a frontend-specific `.npmrc` with the same security settings:

```ini
# .npmrc (frontend)
engine-strict=true
save-exact=true
ignore-scripts=true
```

### 3. Add `npm audit` to Pre-commit

Add `npm audit --production` to the pre-commit hook or CI pipeline to catch known vulnerabilities before they're committed.

### 4. Pin Critical Dependencies

For security-critical packages (auth, crypto, network), use exact versions:

```json
"jsonwebtoken": "9.0.2",
"bcryptjs": "2.4.3",
"helmet": "^7.1.0"
```

---

## Immediate Actions

1. [ ] Add `ignore-scripts=true` to root `.npmrc` — **DONE**
2. [ ] Create `packages/frontend/.npmrc` with security settings — **DONE**
3. [ ] Review all `^` caret-range dependencies and pin critical ones — **IN PROGRESS**
4. [ ] Add `npm audit` to CI pipeline — **PENDING**
5. [ ] Document this policy in AGENTS.md for all agents — **PENDING**

---

## Related

- [[docs/knowledge-library/gates-commit-push]] — Commit/push protocol including security checks
- [[docs/knowledge-library/autonomous-session]] — Unattended operation protocol including skill-chaining
- [[docs/knowledge-library/line-by-line-review]] — Deep review of files including package.json changes