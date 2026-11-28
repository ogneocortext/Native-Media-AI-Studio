# VST Page Line-by-Line Review & Best Practices Improvements

## Summary

| Category | Count |
|----------|-------|
| **Critical Bugs** | 3 |
| **Type Safety Issues** | 8 |
| **Performance Issues** | 5 |
| **Accessibility Issues** | 6 |
| **Code Quality/Smells** | 12 |
| **Best Practice Violations** | 7 |
| **Total Findings** | 41 |

---

## Critical Bugs

### BUG-01: Unused State Variables (lines 651-660)
**File**: `VSTPage.tsx:651-660`
```typescript
const [, setChains] = useState<Chain[]>([]);           // line 651 - DISCARDED getter
const [_presets, _setPresets] = useState<Record<string, Preset[]>>({}); // line 652
const [_processingChain, setProcessingChain] = useState<string | null>(null); // line 658
const [_presets, _setPresets] = useState<Record<string, Preset[]>>({}); // line 652 (duplicate)
```
**Issue**: Using `_` prefix convention for "intentionally unused" but then using the setter. The getter is discarded but setter is used - this is a React anti-pattern that breaks reactivity.
**Fix**: Use proper state variable names: `const [chains, setChains] = useState<Chain[]>([]);`

### BUG-02: `selectedInput` State Initialized but Never Updated (line 304)
**File**: `VSTChainBuilder.tsx:304`
```typescript
const [selectedInput] = useState("");
```
**Issue**: Uses `useState` with only getter (no setter) - `selectedInput` will always be empty string. The `availableInputs` prop is passed but never used for selection.
**Fix**: 
```typescript
const [selectedInput, setSelectedInput] = useState("");
// Add <select> in UI to choose from availableInputs
```

### BUG-03: `selectedInput` Used in Process But Never Set (line 356)
```typescript
const handleProcess = () => {
  onProcess(chainName, selectedInput || undefined); // always empty
};
```
**Issue**: Combined with BUG-02, the input path is always undefined.

---

## Type Safety Issues

### TS-01: `any` Type in loadAll (line 673-674)
```typescript
fetch(`${api}/api/vst/plugins`).then(r => r.json()),  // implicit any
fetch(`${api}/api/vst/chains`).then(r => r.json()),   // implicit any
```
**Fix**: Add explicit types:
```typescript
fetch(`${api}/api/vst/plugins`).then(r => r.json() as Promise<{plugins: PluginInfo[]}>)
```

### TS-02: Implicit `any` in map callback (line 750)
```typescript
data.files?.map((f: { path: string }) => f.path)  // should use proper type
```
**Fix**: Define `AudioFile` interface and use it.

### TS-03: Missing Return Type on `loadAll` (line 669)
```typescript
const loadAll = async () => {  // implicit Promise<void>
```

### TS-04: Implicit `any` in catch blocks (lines 679, 692, 709, 720, 739, 752, 792)
```typescript
} catch (e) {  // e is any
```
**Fix**: `} catch (e: unknown) { console.error("...", e instanceof Error ? e.message : String(e)); }`

### TS-05: Missing `React.ReactNode` for icon prop (line 665)
```typescript
icon: React.ReactNode;  // in tabs array - should be explicit
```

### TS-06: Unused Destructured Variables (lines 651, 652, 658, 659, 660)
```typescript
const [_presets, _setPresets] = useState(...);  // _presets unused
const [_processingChain, setProcessingChain] = useState(...);  // _processingChain unused
```

### TS-07: `as any` in fetch calls (line 673-674, 688-689)
```typescript
.then(r => r.json())  // should be typed
```

### TS-08: Missing Generic on `useState` for chains (line 651)
```typescript
const [, setChains] = useState<Chain[]>([]);  // getter discarded
```

---

## Performance Issues

### PERF-01: Missing `React.memo` on `VSTPluginCard` (line 116)
**Issue**: Component re-renders on every parent render even when props unchanged. Wraps expensive parameter loading logic.

### PERF-02: Missing `React.memo` on `VSTChainBuilder` (line 292)
**Issue**: Large component re-renders on every parent state change.

### PERF-03: Inline Object/Array Creation in Render (lines 439, 465, 614-617)
```typescript
style={{
  background: `${plugin.category === 'instrument' ? TK.magenta : ...}22`,  // recreated every render
```
**Fix**: Move category color computation to `useMemo` or CSS classes.

### PERF-04: Inline Function Creation in Map (lines 461, 466, 603)
```typescript
plugin.parameters.slice(0, 4).map((param) => (
  onChange={(e) => updateParameter(index, param.name, parseFloat(e.target.value))}
```
**Fix**: Use `useCallback` for `updateParameter` or memoize the callback.

### PERF-05: `filteredPlugins` Recomputes on Every Keystroke (line 308)
```typescript
const filteredPlugins = useMemo(() => { ... }, [plugins, searchQuery]);
```
**Issue**: `searchQuery` changes on every keystroke, but this is acceptable. Consider debouncing.

---

## Accessibility Issues

### A11Y-01: Missing `aria-label` on Icon Buttons (lines 214, 223, 420, 428, 488, 504, 584, 589, 604)
```typescript
<button onClick={...} title="Load Parameters">  // title not sufficient for screen readers
```
**Fix**: Add `aria-label="Load parameters for {plugin.name}"`

### A11Y-02: Missing `aria-expanded` on Dropdowns (lines 372, 381, 593)
```typescript
<select>  // native select is accessible, but custom dropdowns need aria-expanded
```

### A11Y-03: Modal Missing `role="dialog"` and `aria-modal` (line 577)
```typescript
<div className="fixed inset-0 z-50 ...">  // missing role="dialog" aria-modal="true"
```

### A11Y-04: Modal Focus Trap Missing (line 577)
**Issue**: Modal opens but focus not trapped. Tab key cycles through background content.

### A11Y-05: Missing `aria-live` for Loading States (lines 789, 688, 686)
```typescript
{loading ? <Spinner /> : <Sparkles />}  // screen readers don't announce
```
**Fix**: Add `aria-live="polite"` region for loading announcements.

### A11Y-06: Input Missing Associated Label (line 593)
```typescript
<input placeholder="Search plugins..." />  // no <label htmlFor>
```
**Fix**: Add `<label htmlFor="plugin-search">Search plugins</label>` with `id="plugin-search"`

---

## Code Quality / Smells

### SMELL-01: Magic Numbers (lines 302, 303, 377-389, 469)
```typescript
const [sampleRate] = useState(44100);  // magic number
const [blockSize] = useState(512);
step={(param.max - param.min) / 1000}  // magic divisor
```
**Fix**: Define constants: `const DEFAULT_SAMPLE_RATE = 44100;`

### SMELL-02: Duplicate Category Color Logic (lines 139, 169, 439, 476, 614, 625)
```typescript
plugin.category === 'instrument' ? TK.magenta : plugin.category === 'midi' ? TK.violet : TK.cyan
```
Repeated 6+ times. **Fix**: Create `getCategoryColor(category)` utility function.

### SMELL-03: Duplicate Category Icon Logic (lines 145, 174, 442, 618)
```typescript
plugin.category === 'instrument' ? <Piano /> : plugin.category === 'midi' ? <ListMusic /> : <Zap />
```
Repeated 4+ times. **Fix**: Create `getCategoryIcon(category)` utility.

### SMELL-04: Inline Styles Overuse (100+ occurrences)
```typescript
style={{ background: TK.panel, border: `1px solid ${TK.faint}` }}
```
**Fix**: Use CSS Modules or Tailwind classes for repeated styles.

### SMELL-04: Hardcoded Color Strings in Template Literals (lines 170, 171, 439, 440, 476, 615, 616, 625, 626)
```typescript
background: `${categoryColors[plugin.category] || TK.cyan}22`
```
**Fix**: Use CSS custom properties or opacity utilities.

### SMELL-05: Hardcoded `"px"` in Inline Styles (lines 262, 473, 479)
```typescript
className="w-full h-1.5"  // Tailwind class, but inline styles use px
```

### SMELL-06: Commented Out Code (line 854)
```tsx
{null /* Preset management UI would go here */}
```
**Fix**: Remove or implement.

### SMELL-07: Duplicate `TK` Object Access in JSX (100+ times)
```tsx
style={{ background: `${TK.cyan}22`, border: `1px solid ${TK.cyan}44` }}
```
**Fix**: Create CSS classes or use CSS variables.

### SMELL-08: Inconsistent Naming (lines 651, 652, 658, 659)
```typescript
const [, setChains] = ...;  // underscore prefix for unused
const [_presets, _setPresets] = ...;  // inconsistent prefix
```

### SMELL-09: Long Component Files (902 lines)
**Issue**: Single file with 5 components. **Fix**: Split into separate files.

### SMELL-09: Unused Import (line 16)
```typescript
import { ..., X, ... } from "lucide-react";  // X imported but not used
```

### SMELL-10: Inconsistent Boolean Props (lines 216, 422, 430, 535)
```tsx
disabled={loadingParams}
disabled={index === 0}
disabled={isProcessing}
```
Some use boolean, some use expression. Be consistent.

### SMELL-11: Inconsistent Arrow Function Styles
```typescript
const fmtTime = (sec: number): string => { ... }
const loadAll = async () => { ... }
const handleSaveChain = async (chain: Chain) => { ... }
```

### SMELL-12: Missing Error Boundaries
No error boundary around async operations that could crash the UI.

---

## Best Practice Violations

### BP-01: Direct DOM Manipulation in `fmtTime` (line 98)
```typescript
return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
```
**Fix**: Use `Intl.DateTimeFormat` or a proper date library.

### BP-02: Missing Request Deduplication
```typescript
fetch(`${api}/api/vst/plugins/${plugin.name}/parameters`)
```
Multiple rapid clicks could fire duplicate requests. **Fix**: Add abort controller or request deduplication.

### BP-03: Missing AbortController for Fetch (lines 128, 673, 674, 688, 699, 728)
```typescript
const res = await fetch(...)  // no abort signal
```
**Fix**: Pass `signal` from `AbortController` tied to component lifecycle.

### BP-04: Console Logging in Production Code (lines 133, 679, 692, 709, 720, 739, 752)
```typescript
console.error("Failed to load VST data:", e);
```
**Fix**: Use structured logger or remove in production build.

### BP-05: Missing Retry Logic for Network Requests
No retry on transient failures (5xx, network errors).

### BP-06: Missing Request Timeout
```typescript
await fetch(...)  // no timeout
```
**Fix**: Use `AbortController` with timeout.

### BP-07: Inline Event Handlers with Inline Arrow Functions (100+ occurrences)
```tsx
onClick={(e) => { e.stopPropagation(); handleLoadParams(); }}
```
**Fix**: Use `useCallback` or define handlers outside render.

---

## Recommended Refactoring Priority

### Phase 1: Critical Fixes (Do First)
1. Fix BUG-01, BUG-02, BUG-03 (state management bugs)
2. Fix TS-01 through TS-08 (type safety)
3. Add missing ARIA attributes (A11Y-01 through A11Y-06)

### Phase 2: Performance & Quality
3. Add `React.memo` to `VSTPluginCard` and `VSTChainBuilder`
4. Extract category color/icon utilities
5. Add `React.memo` to plugin card
6. Add `useCallback` for event handlers

### Phase 3: Architecture & Maintainability
7. Split into separate files: `VSTPluginCard.tsx`, `VSTChainBuilder.tsx`, `VSTPage.tsx`
8. Create CSS Modules for repeated styles
9. Add `AbortController` for all fetch calls
10. Add request deduplication for parameter loading
11. Add error boundary
12. Add unit tests for pure functions (`fmtTime`, category utilities)

---

## Specific Code Fixes

### Fix 1: State Management Bugs
```diff
- const [, setChains] = useState<Chain[]>([]);
- const [_presets, _setPresets] = useState<Record<string, Preset[]>>({});
- const [_processingChain, setProcessingChain] = useState<string | null>(null);
+ const [chains, setChains] = useState<Chain[]>([]);
+ const [presets, setPresets] = useState<Record<string, Preset[]>>({});
+ const [processingChain, setProcessingChain] = useState<string | null>(null);
+ const [availableInputs, setAvailableInputs] = useState<string[]>([]);
+ const [selectedInput, setSelectedInput] = useState("");
```

### Fix 2: Add Category Utilities
```typescript
// utils/vst-category.ts
export const getCategoryColor = (category: string) => ({
  effect: TK.cyan,
  instrument: TK.magenta,
  midi: TK.violet,
}[category] || TK.cyan);

export const getCategoryIcon = (category: string) => ({
  effect: <Zap size={14} />,
  instrument: <Piano size={14} />,
  midi: <ListMusic size={14} />,
}[category] || <PlugZap size={14} />);
```

### Fix 3: Add AbortController to Fetch
```typescript
const controller = new AbortController();
const res = await fetch(url, { signal: controller.signal });
// cleanup in useEffect return
```

### Fix 4: Add ARIA to Modal
```tsx
<div 
  role="dialog" 
  aria-modal="true" 
  aria-labelledby="modal-title"
  className="fixed inset-0 z-50 flex items-center justify-center p-4"
  style={{ background: "rgba(0,0,0,0.8)" }}
>
  <div id="modal-title" className="sr-only">Add Plugin</div>
  ...
</div>
```

### Fix 5: Add useCallback to Event Handlers
```typescript
const handleLoadParams = useCallback(async (plugin: PluginInfo) => {
  if (params.length > 0) {
    setShowParams(!showParams);
    return;
  }
  // ...
}, [params, showParams]);
```

---

## Testing Recommendations

1. **Unit Tests**: 
   - `fmtTime` with various inputs (0, 59, 60, 3600, 3661)
   - Category utilities with all categories + unknown
   - `filteredPlugins` filtering logic

2. **Integration Tests**:
   - Plugin card parameter loading
   - Chain builder add/remove/move
   - Modal open/close focus trap

3. **E2E Tests** (Playwright):
   - Scan plugins flow
   - Build chain → process audio
   - Tab switching preserves state

---

## Migration Plan

1. **Week 1**: Critical bug fixes + TypeScript fixes
2. **Week 2**: Accessibility + Performance (React.memo, useCallback)
3. **Week 3**: Code splitting + CSS Modules + AbortController
4. **Week 4**: Tests + Documentation + Error boundary

---

## Files to Create/Modify

### New Files
- `src/features/vst/components/VSTPluginCard.tsx`
- `src/features/vst/components/VSTChainBuilder.tsx`
- `src/features/vst/components/VSTPluginPicker.tsx`
- `src/features/vst/utils/vst-category.ts`
- `src/features/vst/hooks/useVSTPlugins.ts`
- `src/features/vst/hooks/useVSTChains.ts`
- `src/features/vst/__tests__/vst-category.test.ts`
- `src/features/vst/__tests__/VSTPluginCard.test.tsx`

### Modified Files
- `src/features/vst/VSTPage.tsx` (split into smaller components)
- `src/features/vst/index.ts` (barrel exports)

---

## Estimated Effort

| Task | Effort |
|------|--------|
| Critical bug fixes | 4 hours |
| TypeScript fixes | 3 hours |
| Accessibility fixes | 4 hours |
| Performance optimization | 6 hours |
| Code splitting + CSS Modules | 8 hours |
| Tests | 8 hours |
| **Total** | **~33 hours** |

---

*Review completed: 2026-11-08*
*Reviewer: Automated line-by-line review*
*Total lines reviewed: 902*