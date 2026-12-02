/**
 * ShortcutsCheatsheet — global keyboard-shortcuts reference opened with
 * Shift+? (or Shift+/). Lists every registered shortcut grouped by category.
 *
 * Rendered once by `Layout` so it's reachable from any route.
 */

import { useState, useCallback } from "react";
import { createPortal } from "react-dom";
import { Keyboard, X, HelpCircle } from "lucide-react";
import { getDefaultShortcuts } from "../../hooks/useKeyboardShortcuts";

interface ShortcutsCheatsheetProps {
  isOpen: boolean;
  onClose: () => void;
}

export function ShortcutsCheatsheet({ isOpen, onClose }: ShortcutsCheatsheetProps) {
  const [shortcuts] = useState(() => getDefaultShortcuts(() => undefined));

  const byCategory = useCallback(() => {
    const map = new Map<string, typeof shortcuts>();
    for (const s of shortcuts) {
      const arr = map.get(s.category) ?? [];
      arr.push(s);
      map.set(s.category, arr);
    }
    return Array.from(map.entries());
  }, [shortcuts]);

  if (!isOpen) return null;

  return createPortal(
    <div className="fixed inset-0 z-50 flex items-center justify-center overflow-hidden">
      <div className="absolute inset-0 bg-black/55 backdrop-blur-sm" onClick={onClose} />
      <div className="relative w-full max-w-3xl mx-4 bg-card border border-border rounded-2xl shadow-2xl overflow-hidden animate-slide-down">
        <div className="flex items-center gap-3 p-4 border-b border-border">
          <HelpCircle size={18} className="text-muted-foreground" />
          <span className="font-medium">Keyboard shortcuts</span>
          <Keyboard className="text-muted-foreground" size={18} onClick={onClose} />
          <button
            onClick={onClose}
            className="ml-auto p-1 text-muted-foreground hover:text-foreground"
            aria-label="Close"
          >
            <X size={16} />
          </button>
        </div>
        <div className="p-4 overflow-y-auto max-h-[70vh]">
          {byCategory().map(([category, items]) => (
            <section key={category} className="mb-6 last:mb-0">
              <h3 className="text-xs uppercase tracking-widest text-muted-foreground mb-3">
                {category}
              </h3>
              <div className="space-y-1.5">
                {items.map((s) => (
                  <div
                    key={s.key}
                    className="flex items-start gap-3 text-sm"
                  >
                    <div className="flex items-center gap-1.5 text-muted-foreground shrink-0">
                      {s.ctrlKey && <span className="text-[10px] font-mono bg-muted px-1 py-0.5 rounded">&#x2318;</span>}
                      {s.shiftKey && <span className="text-[10px] font-mono bg-muted px-1 py-0.5 rounded">&#x21e7;</span>}
                      {s.altKey && <span className="text-[10px] font-mono bg-muted px-1 py-0.5 rounded">&#x2325;</span>}
                      <span
                        className="text-xs font-mono text-foreground bg-muted/50 px-1.5 py-0.5 rounded border border-border/50"
                      >
                        {s.key.toUpperCase()}
                      </span>
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="font-medium text-foreground">{s.key.toUpperCase()}</div>
                      <div className="text-xs text-muted-foreground">{s.description}</div>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          ))}
          <p className="mt-4 text-xs text-muted-foreground text-center">
            Some shortcuts are disabled while typing in an input. Open the Command Palette with{" "}
            <span className="font-mono">&#x2318;K</span> from anywhere.
          </p>
        </div>
      </div>
    </div>,
    document.body,
  );
}
