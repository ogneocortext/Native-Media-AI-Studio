import { useState, useCallback, useEffect } from "react";
import {
  X,
  Plus,
  Trash2,
  Save,
  FileJson,
  Clock,
  ChevronDown,
  ChevronRight,
  Zap,
  Eye,
} from "lucide-react";
import {
  type LyricsData,
  type LyricLine,
  ANIMATION_TYPES,
  EXIT_ANIMATION_TYPES,
  LOOP_ANIMATION_TYPES,
  createDefaultAnimation,
  exportLyricsToJSON,
  importLyricsFromJSON,
  validateLyricsData,
} from "../../visualizer/lyricsData";
import styles from "./LyricsEditorModal.module.css";

interface LyricsEditorModalProps {
  isOpen: boolean;
  onClose: () => void;
  lyricsData: LyricsData;
  onSave: (data: LyricsData) => void;
  trackName?: string;
  currentTime?: number;
  isPlaying?: boolean;
  onCaptureTime?: (type: "start" | "end") => number | null;
}

export function LyricsEditorModal({
  isOpen,
  onClose,
  lyricsData,
  onSave,
  trackName,
  currentTime = 0,
  isPlaying = false,
  onCaptureTime,
}: LyricsEditorModalProps) {
  const [data, setData] = useState<LyricsData>(lyricsData);
  const [jsonMode, setJsonMode] = useState(false);
  const [jsonText, setJsonText] = useState("");
  const [expandedLines, setExpandedLines] = useState<Set<string>>(new Set());
  const [errors, setErrors] = useState<string[]>([]);
  const [activeTab, setActiveTab] = useState<"lines" | "theme" | "effects">("lines");

  // Sync data when lyricsData changes (e.g., loaded from DB)
  useEffect(() => {
    if (isOpen) {
      setData(lyricsData);
      setErrors([]);
      setJsonMode(false);
    }
  }, [isOpen, lyricsData]);

  // Escape closes the modal — agents and keyboard users need a way out that
  // doesn't require finding the small close button.
  useEffect(() => {
    if (!isOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [isOpen, onClose]);

  const toggleLineExpanded = useCallback((id: string) => {
    setExpandedLines((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }, []);

  const handleAddLine = useCallback(() => {
    const lastLine = data.lines.at(-1);
    const startTime = lastLine ? lastLine.end : Math.floor(currentTime);
    const newLine: LyricLine = {
      id: `line-${Date.now()}`,
      start: startTime,
      end: startTime + 5,
      text: "",
      section: "VERSE",
      animation: createDefaultAnimation(),
      transition: { type: "dissolve", duration: 0.3, easing: "easeInOut" },
    };
    setData((prev) => ({ ...prev, lines: [...prev.lines, newLine] }));
    // Auto-expand the new line
    setExpandedLines((prev) => new Set([...prev, newLine.id]));
  }, [data.lines, currentTime]);

  const handleDeleteLine = useCallback((id: string) => {
    setData((prev) => ({ ...prev, lines: prev.lines.filter((l) => l.id !== id) }));
    setExpandedLines((prev) => {
      const next = new Set(prev);
      next.delete(id);
      return next;
    });
  }, []);

  const handleLineChange = useCallback((id: string, field: keyof LyricLine, value: unknown) => {
    setData((prev) => ({
      ...prev,
      lines: prev.lines.map((l) => (l.id === id ? { ...l, [field]: value } : l)),
    }));
  }, []);

  const handleCaptureStart = useCallback(
    (id: string) => {
      const time = onCaptureTime ? onCaptureTime("start") : currentTime;
      if (time !== null) {
        handleLineChange(id, "start", Math.round(time * 10) / 10);
      }
    },
    [currentTime, onCaptureTime, handleLineChange],
  );

  const handleCaptureEnd = useCallback(
    (id: string) => {
      const time = onCaptureTime ? onCaptureTime("end") : currentTime;
      if (time !== null) {
        handleLineChange(id, "end", Math.round(time * 10) / 10);
      }
    },
    [currentTime, onCaptureTime, handleLineChange],
  );

  const handleToggleJson = useCallback(() => {
    if (jsonMode) {
      try {
        const parsed = importLyricsFromJSON(jsonText);
        setData(parsed);
        setErrors([]);
        setJsonMode(false);
      } catch (e) {
        setErrors([`Invalid JSON: ${e instanceof Error ? e.message : String(e)}`]);
      }
    } else {
      setJsonText(exportLyricsToJSON(data));
      setJsonMode(true);
    }
  }, [jsonMode, jsonText, data]);

  const handleSave = useCallback(() => {
    const validationErrors = validateLyricsData(data);
    if (validationErrors.length > 0) {
      setErrors(validationErrors);
      return;
    }
    setErrors([]);
    onSave(data);
  }, [data, onSave]);

  const handleImportJson = useCallback(() => {
    try {
      const parsed = importLyricsFromJSON(jsonText);
      setData(parsed);
      setErrors([]);
    } catch (e) {
      setErrors([`Invalid JSON: ${e instanceof Error ? e.message : String(e)}`]);
    }
  }, [jsonText]);

  // Helper for animation sub-fields
  const handleAnimChange = useCallback(
    (id: string, phase: "enter" | "exit" | "loop", field: string, value: unknown) => {
      setData((prev) => ({
        ...prev,
        lines: prev.lines.map((l) => {
          if (l.id !== id) return l;
          const currentPhase = l.animation?.[phase] ?? {};
          return {
            ...l,
            animation: { ...l.animation, [phase]: { ...currentPhase, [field]: value } },
          };
        }),
      }));
    },
    [],
  );

  const handleBeatReactChange = useCallback((id: string, field: string, value: unknown) => {
    setData((prev) => ({
      ...prev,
      lines: prev.lines.map((l) => {
        if (l.id !== id) return l;
        const current = l.animation?.beatReact ?? {};
        return { ...l, animation: { ...l.animation, beatReact: { ...current, [field]: value } } };
      }),
    }));
  }, []);

  if (!isOpen) return null;

  return (
    <div className={styles.overlay} onClick={onClose}>
      <div className={styles.modal} onClick={(e) => e.stopPropagation()}>
        <div className={styles.header}>
          <div className={styles.titleRow}>
            <FileJson size={18} />
            <h2 className={styles.title}>Lyrics Editor{trackName ? ` — ${trackName}` : ""}</h2>
          </div>
          <div className={styles.headerActions}>
            <button
              className={`${styles.btn} ${styles.btnSm}`}
              onClick={handleToggleJson}
              title={jsonMode ? "Visual Editor" : "JSON Editor"}
            >
              {jsonMode ? (
                <>
                  <Eye size={14} /> Visual
                </>
              ) : (
                <>
                  <FileJson size={14} /> JSON
                </>
              )}
            </button>
            <button className={`${styles.btn} ${styles.btnSm}`} onClick={onClose}>
              <X size={14} />
            </button>
          </div>
        </div>

        {errors.length > 0 && (
          <div className={styles.errors}>
            {errors.map((e, i) => (
              <div key={i} className={styles.error}>
                {e}
              </div>
            ))}
          </div>
        )}

        {jsonMode ? (
          <div className={styles.jsonEditor}>
            <textarea
              className={styles.jsonTextarea}
              value={jsonText}
              onChange={(e) => setJsonText(e.target.value)}
              spellCheck={false}
            />
            <div className={styles.jsonActions}>
              <button className={styles.btn} onClick={handleImportJson}>
                Import from JSON
              </button>
              <button className={styles.btn} onClick={() => setJsonText(exportLyricsToJSON(data))}>
                Format JSON
              </button>
            </div>
          </div>
        ) : (
          <>
            {/* Tab Navigation */}
            <div className={styles.tabs}>
              <button
                className={`${styles.tab} ${activeTab === "lines" ? styles.tabActive : ""}`}
                onClick={() => setActiveTab("lines")}
              >
                Lines ({data.lines.length})
              </button>
              <button
                className={`${styles.tab} ${activeTab === "theme" ? styles.tabActive : ""}`}
                onClick={() => setActiveTab("theme")}
              >
                Colors
              </button>
              <button
                className={`${styles.tab} ${activeTab === "effects" ? styles.tabActive : ""}`}
                onClick={() => setActiveTab("effects")}
              >
                Effects
              </button>
            </div>

            <div className={styles.body}>
              {/* Lines Tab */}
              {activeTab === "lines" && (
                <div className={styles.linesTab}>
                  <div className={styles.linesToolbar}>
                    <button
                      className={`${styles.btn} ${styles.btnPrimary}`}
                      onClick={handleAddLine}
                    >
                      <Plus size={14} /> Add Line
                    </button>
                    {isPlaying && (
                      <span className={styles.liveBadge}>
                        <Eye size={12} /> Live — {currentTime.toFixed(1)}s
                      </span>
                    )}
                  </div>

                  {data.lines.length === 0 ? (
                    <div className={styles.emptyState}>
                      <p>No lyrics yet. Click "Add Line" to start.</p>
                      <p className={styles.emptyHint}>
                        Tip: Play the track and use the ⏱ button to capture exact timings.
                      </p>
                    </div>
                  ) : (
                    <div className={styles.linesList}>
                      {data.lines.map((line, i) => (
                        <div key={line.id} className={styles.lineItem}>
                          <div className={styles.lineHeader}>
                            <button
                              className={styles.lineToggle}
                              onClick={() => toggleLineExpanded(line.id)}
                            >
                              {expandedLines.has(line.id) ? (
                                <ChevronDown size={14} />
                              ) : (
                                <ChevronRight size={14} />
                              )}
                            </button>
                            <span className={styles.lineNumber}>{i + 1}</span>
                            <div
                              className={styles.sectionDot}
                              style={{ background: data.colorScheme?.[line.section] ?? "#808080" }}
                              title={line.section}
                            />
                            <input
                              className={styles.lineTextInput}
                              value={line.text}
                              onChange={(e) => handleLineChange(line.id, "text", e.target.value)}
                              placeholder="Type lyric text..."
                            />
                            <span className={styles.lineTime}>
                              {line.start.toFixed(1)}s – {line.end.toFixed(1)}s
                            </span>
                            <button
                              className={styles.lineDelete}
                              onClick={() => handleDeleteLine(line.id)}
                              title="Delete line"
                            >
                              <Trash2 size={12} />
                            </button>
                          </div>

                          {expandedLines.has(line.id) && (
                            <div className={styles.lineDetails}>
                              {/* Timing with capture buttons */}
                              <div className={styles.detailGroup}>
                                <h4>
                                  <Clock size={12} /> Timing
                                </h4>
                                <div className={styles.detailRow}>
                                  <label>Start</label>
                                  <input
                                    type="number"
                                    step="0.1"
                                    value={line.start}
                                    onChange={(e) =>
                                      handleLineChange(
                                        line.id,
                                        "start",
                                        parseFloat(e.target.value) || 0,
                                      )
                                    }
                                  />
                                  <button
                                    className={`${styles.btn} ${styles.btnXs}`}
                                    onClick={() => handleCaptureStart(line.id)}
                                    title="Set to current playback time"
                                  >
                                    ⏱
                                  </button>
                                </div>
                                <div className={styles.detailRow}>
                                  <label>End</label>
                                  <input
                                    type="number"
                                    step="0.1"
                                    value={line.end}
                                    onChange={(e) =>
                                      handleLineChange(
                                        line.id,
                                        "end",
                                        parseFloat(e.target.value) || 0,
                                      )
                                    }
                                  />
                                  <button
                                    className={`${styles.btn} ${styles.btnXs}`}
                                    onClick={() => handleCaptureEnd(line.id)}
                                    title="Set to current playback time"
                                  >
                                    ⏱
                                  </button>
                                </div>
                                <div className={styles.detailRow}>
                                  <label>Section</label>
                                  <select
                                    value={line.section}
                                    onChange={(e) =>
                                      handleLineChange(line.id, "section", e.target.value)
                                    }
                                    className={styles.selectInline}
                                  >
                                    {Object.keys(data.colorScheme ?? {}).map((s) => (
                                      <option key={s} value={s}>
                                        {s}
                                      </option>
                                    ))}
                                  </select>
                                </div>
                              </div>

                              {/* Animation (collapsed by default into a single row) */}
                              <div className={styles.detailGroup}>
                                <h4>
                                  <Zap size={12} /> Animation
                                </h4>
                                <div className={styles.detailRow}>
                                  <label>Enter</label>
                                  <select
                                    value={line.animation?.enter?.type ?? "fadeInUp"}
                                    onChange={(e) =>
                                      handleAnimChange(line.id, "enter", "type", e.target.value)
                                    }
                                  >
                                    {ANIMATION_TYPES.map((t) => (
                                      <option key={t} value={t}>
                                        {t}
                                      </option>
                                    ))}
                                  </select>
                                  <label>Exit</label>
                                  <select
                                    value={line.animation?.exit?.type ?? "fadeOut"}
                                    onChange={(e) =>
                                      handleAnimChange(line.id, "exit", "type", e.target.value)
                                    }
                                  >
                                    {EXIT_ANIMATION_TYPES.map((t) => (
                                      <option key={t} value={t}>
                                        {t}
                                      </option>
                                    ))}
                                  </select>
                                </div>
                                <div className={styles.detailRow}>
                                  <label>Loop</label>
                                  <select
                                    value={line.animation?.loop?.type ?? "none"}
                                    onChange={(e) =>
                                      handleAnimChange(line.id, "loop", "type", e.target.value)
                                    }
                                  >
                                    {LOOP_ANIMATION_TYPES.map((t) => (
                                      <option key={t} value={t}>
                                        {t}
                                      </option>
                                    ))}
                                  </select>
                                  <label>Intensity</label>
                                  <input
                                    type="number"
                                    step="0.1"
                                    min="0"
                                    max="1"
                                    value={line.animation?.loop?.intensity ?? 0.5}
                                    onChange={(e) =>
                                      handleAnimChange(
                                        line.id,
                                        "loop",
                                        "intensity",
                                        parseFloat(e.target.value) || 0.5,
                                      )
                                    }
                                  />
                                </div>
                              </div>

                              {/* Beat React */}
                              <div className={styles.detailGroup}>
                                <h4>Beat React</h4>
                                <div className={styles.detailRow}>
                                  <label>Scale</label>
                                  <input
                                    type="range"
                                    min="0.5"
                                    max="2"
                                    step="0.1"
                                    value={line.animation?.beatReact?.scale ?? 1}
                                    onChange={(e) =>
                                      handleBeatReactChange(
                                        line.id,
                                        "scale",
                                        parseFloat(e.target.value),
                                      )
                                    }
                                  />
                                  <span className={styles.rangeVal}>
                                    {(line.animation?.beatReact?.scale ?? 1).toFixed(1)}
                                  </span>
                                </div>
                                <div className={styles.detailRow}>
                                  <label>Glow</label>
                                  <input
                                    type="range"
                                    min="0"
                                    max="1"
                                    step="0.1"
                                    value={line.animation?.beatReact?.glow ?? 0.5}
                                    onChange={(e) =>
                                      handleBeatReactChange(
                                        line.id,
                                        "glow",
                                        parseFloat(e.target.value),
                                      )
                                    }
                                  />
                                  <span className={styles.rangeVal}>
                                    {(line.animation?.beatReact?.glow ?? 0.5).toFixed(1)}
                                  </span>
                                </div>
                              </div>
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {/* Colors Tab */}
              {activeTab === "theme" && (
                <div className={styles.themeTab}>
                  <div className={styles.section}>
                    <div className={styles.sectionHeader}>
                      <h3>Section Colors</h3>
                    </div>
                    <div className={styles.colorsGrid}>
                      {Object.entries(data.colorScheme ?? {}).map(([section, color]) => (
                        <div key={section} className={styles.colorRow}>
                          <input
                            type="color"
                            value={color}
                            onChange={(e) =>
                              setData((prev) => ({
                                ...prev,
                                colorScheme: { ...prev.colorScheme, [section]: e.target.value },
                              }))
                            }
                          />
                          <span className={styles.colorLabel}>{section}</span>
                          <span className={styles.colorHex}>{color}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              )}

              {/* Effects Tab */}
              {activeTab === "effects" && (
                <div className={styles.effectsTab}>
                  <div className={styles.section}>
                    <div className={styles.sectionHeader}>
                      <h3>Global Effects</h3>
                    </div>
                    <div className={styles.togglesGrid}>
                      {Object.entries(data.globalEffects ?? {}).map(([key, val]) => (
                        <label key={key} className={styles.toggle}>
                          <input
                            type="checkbox"
                            checked={!!val}
                            onChange={(e) =>
                              setData((prev) => ({
                                ...prev,
                                globalEffects: { ...prev.globalEffects, [key]: e.target.checked },
                              }))
                            }
                          />
                          <span>{key}</span>
                        </label>
                      ))}
                    </div>
                  </div>
                </div>
              )}
            </div>
          </>
        )}

        <div className={styles.footer}>
          <button className={styles.btn} onClick={onClose}>
            Cancel
          </button>
          <button className={`${styles.btn} ${styles.btnPrimary}`} onClick={handleSave}>
            <Save size={14} /> Save Lyrics
          </button>
        </div>
      </div>
    </div>
  );
}
