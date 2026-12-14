/**
 * AudioAnalysisPage — upload, analyze, and visualize a single audio track.
 *
 * REFACTORED VERSION — simplified orchestrator that delegates UI to extracted
 * components/hooks and drives analysis through `useAudioAnalysis`.
 */
import { useState, useEffect, useRef } from "react";
import {
  BarChart3,
  Film,
  Loader2,
  RefreshCw,
  Slash,
  Sparkles,
  Scissors,
  AlertCircle,
} from "lucide-react";
import { getCudaStatus, separateAudioFile } from "../../services/api";
import { SEPARATION_FAILED_HEADLINE, friendlyPipelineError } from "../../utils/errorCopy";
import { useAudioAnalysis } from "../../hooks/useAudioAnalysis";
import { useAudioLibrary } from "../../hooks/useAudioLibrary";
import { AudioTransport } from "../../components/audio";
import { DS } from "../../styles/designSystem";
import { useNavigate } from "react-router-dom";
import { setPendingTrack } from "../../utils/pendingTrack";

// Extracted components
import { BeatDensityChart, buildBeatDensity } from "./components/BeatDensityChart";
import { EnergyChart } from "./components/EnergyChart";
import { SectionsDisplay } from "./components/SectionsDisplay";
import { LibraryTrackList } from "./components/LibraryTrackList";
import { AnalysisCards } from "./components/AnalysisCards";
import { AudioTrimModal } from "./components/AudioTrimModal";
import { MasteringPanel } from "./components/MasteringPanel";

// Extracted utils
import { validateAudioFile } from "./utils/fileValidation";

export function AudioAnalysisPage() {
  const audio = useAudioAnalysis();
  const { refresh: refreshLibrary } = useAudioLibrary();
  const [file, setFile] = useState<File | null>(null);
  const [libraryTrack, setLibraryTrack] = useState<string | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [cudaAvailable, setCudaAvailable] = useState(false);
  const [showTrimModal, setShowTrimModal] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const navigate = useNavigate();

  useEffect(() => {
    void getCudaStatus().then((status) => setCudaAvailable(!!status.available));
  }, []);

  const handleFileSelect = (selectedFile: File) => {
    const validation = validateAudioFile(selectedFile);
    if (!validation.valid) {
      setError(validation.error ?? "Invalid file");
      return;
    }
    setError(null);
    setFile(selectedFile);
    setLibraryTrack(null);
  };

  const handleLibrarySelect = (filename: string) => {
    setLibraryTrack(filename);
    setFile(null);
    setError(null);
  };

  const handleAnalyze = async (useCuda = false) => {
    if (!file && !libraryTrack) {
      setError("Please select a file or track first");
      return;
    }

    setAnalyzing(true);
    setError(null);

    try {
      if (file) {
        await audio.analyze(file, "sonara", useCuda);
      } else if (libraryTrack) {
        await audio.ensure(libraryTrack, "sonara");
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Analysis failed");
    } finally {
      setAnalyzing(false);
    }
  };

  const handleSeparateStems = async () => {
    if (!audio.summary?.filename) return;

    try {
      await separateAudioFile(audio.summary.filename);
    } catch (e) {
      setError(e instanceof Error ? e.message : SEPARATION_FAILED_HEADLINE);
    }
  };

  const handleGenerateVideo = () => {
    if (!audio.summary?.filename) return;

    setPendingTrack(audio.summary.filename);
    void navigate("/video-generation");
  };

  const beatDensityData = audio.analysis
    ? buildBeatDensity(audio.analysis.beat_times, audio.analysis.sections)
    : [];

  const energyData =
    audio.analysis?.energy_curve.map((v, i) => ({
      time: i,
      energy: v,
    })) ?? [];

  // `stored_path` is the absolute on-disk path (e.g. D:\...\output\audio\track.wav)
  // and is NOT a valid input for /api/audio/file/{filename}, which resolves under
  // output/audio/. Prefer the output-relative path, then the bare filename.
  const filename =
    audio.analysis?.relative_path ??
    audio.summary?.filename ??
    audio.analysis?.stored_path ??
    null;
  const audioUrl = filename ? `/api/audio/file/${encodeURIComponent(filename)}` : null;

  return (
    <div className={DS.pageFull}>
      <div className="mb-6 flex items-center justify-between">
        <div>
          <h1 className={DS.pageTitle}>
            <BarChart3 size={24} className="text-[var(--color-accent)]" />
            Audio Analysis
          </h1>
          <p className={DS.pageSubtitle}>
            Upload or select a track to analyze tempo, key, beats, sections, and energy
          </p>
        </div>
        {audio.analysis && (
          <button
            onClick={() => {
              if (audio.summary?.filename) void audio.ensure(audio.summary.filename, "sonara");
            }}
            className="viz-interactive viz-glass btn-ghost"
            title="Refresh analysis"
          >
            <RefreshCw size={14} />
          </button>
        )}
      </div>

      {/* Empty State — guides first-time users */}
      {!file && !libraryTrack && !audio.analysis && !error && (
        <div className={DS.card} style={{ borderStyle: "dashed" }}>
          <div className="text-center py-8">
            <Film size={32} className="text-[color-mix(in_oklch,var(--color-foreground)_30%,_transparent)] mx-auto mb-4" />
            <h3 className={DS.cardTitle}>Analyze an audio track</h3>
            <p className={`${DS.textXs} mb-6`}>
              Upload an audio file or select one from your library to analyze
              tempo, sections, energy, and beat density.
            </p>
            <div className="flex flex-col sm:flex-row gap-3 justify-center">
              <button
                onClick={() => fileInputRef.current?.click()}
                className={DS.btnSecondary}
              >
                <Sparkles size={14} /> Upload File
              </button>
              <button
                onClick={() => void navigate("/library/audio")}
                className={DS.btnGhost}
              >
                Browse Library
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Upload / Library Selection */}
      {!audio.analysis && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <div className={DS.card}>
            <h3 className={DS.cardTitle}>Upload File</h3>
            <input
              ref={fileInputRef}
              type="file"
              accept="audio/*"
              onChange={(e) => e.target.files?.[0] && handleFileSelect(e.target.files[0])}
              className={DS.input}
            />
            {file && (
              <div className="mt-3 flex items-center justify-between">
                <span className="text-sm text-muted">{file.name}</span>
                <button
                  onClick={() => void handleAnalyze(cudaAvailable)}
                  disabled={analyzing}
                  className={DS.btnPrimarySm}
                >
                  {analyzing ? (
                    <Loader2 size={14} className="animate-spin" />
                  ) : (
                    <Sparkles size={14} />
                  )}
                  Analyze
                </button>
              </div>
            )}
          </div>

          <div className={DS.card}>
            <h3 className={DS.cardTitle}>From Library</h3>
            <LibraryTrackList onSelect={handleLibrarySelect} />
            {libraryTrack && (
              <button
                onClick={() => void handleAnalyze(cudaAvailable)}
                disabled={analyzing}
                className={DS.btnFull}
              >
                {analyzing ? (
                  <Loader2 size={16} className="animate-spin" />
                ) : (
                  <Sparkles size={16} />
                )}
                Analyze {libraryTrack}
              </button>
            )}
          </div>
        </div>
      )}

      {/* Error Display */}
      {error && (
        <div className="viz-glass-accent-2 border border-[color-mix(in_oklch,var(--color-danger)_30%,_transparent)] p-4 flex items-start gap-2 text-[var(--color-danger)] text-sm">
          <AlertCircle size={20} />
          <div>
            <p className="font-semibold">Error</p>
            <p className="text-sm">{friendlyPipelineError(error, "Analysis failed").headline}</p>
          </div>
        </div>
      )}

      {/* Analysis Results */}
      {audio.analysis && (
        <>
          <AnalysisCards analysis={audio.analysis} />

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <BeatDensityChart data={beatDensityData} />
            <EnergyChart data={energyData} />
          </div>

          <SectionsDisplay sections={audio.analysis.sections} />

          {/* Action Buttons */}
          <div className="flex flex-wrap gap-3">
            <button onClick={() => void handleSeparateStems()} className={DS.btnSecondary}>
              <Scissors size={16} />
              Separate Stems
            </button>
            <button onClick={() => setShowTrimModal(true)} className={DS.btnSecondary}>
              <Slash size={16} />
              Trim Audio
            </button>
            <button onClick={handleGenerateVideo} className={DS.btnPrimary}>
              <Film size={16} />
              Generate Video
            </button>
          </div>

          {/* Audio Transport */}
          {audioUrl && (
            <div className={DS.card}>
              <AudioTransport src={audioUrl} ariaLabel="Analysis playback" />
            </div>
          )}

          {/* Mastering Panel */}
          <MasteringPanel onMastered={() => void refreshLibrary()} />
        </>
      )}

      {/* Trim Modal */}
      {showTrimModal && filename && audioUrl && (
        <AudioTrimModal
          isOpen={showTrimModal}
          onClose={() => setShowTrimModal(false)}
          filename={filename}
          audioUrl={audioUrl}
          duration={audio.analysis?.duration_seconds ?? 0}
          sections={audio.analysis?.sections ?? []}
          onSaved={() => {
            setShowTrimModal(false);
            void refreshLibrary();
            if (audio.summary?.filename) void audio.ensure(audio.summary.filename, "sonara");
          }}
          onAnalyzeFile={() => {
            void 0;
          }}
          onSendToKinetic={() => {
            void 0;
          }}
        />
      )}
    </div>
  );
}
