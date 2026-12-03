/**
 * VizExportModal — the "Export MP4" confirmation dialog.
 *
 * Extracted from Visualizer.tsx (T-VIZ-60 slice 4). Starts canvas
 * recording on confirm. Holds no state of its own.
 */
interface VizExportModalProps {
  onClose: () => void;
  onStartRecording: () => void;
}

export function VizExportModal({ onClose, onStartRecording }: VizExportModalProps) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm">
      <div className="bg-gray-900 border border-gray-700 rounded-2xl p-6 max-w-md w-full mx-4 shadow-2xl">
        <h3 className="text-lg font-bold text-white">Export MP4</h3>
        <p className="text-sm text-gray-400 mt-2">
          Record the visualizer canvas as an MP4 file using WebCodecs encoding.
        </p>
        <div className="mt-4 space-y-3">
          <div className="flex items-center justify-between text-sm">
            <span className="text-muted" title="H.264 in an MP4 container — widest compatibility, larger files than WebM">
              Format
            </span>
            <span className="text-white">MP4 (H.264)</span>
          </div>
          <div className="flex items-center justify-between text-sm">
            <span className="text-muted" title="Matches a 60 Hz display — smooth motion, ~2x the frames of 30 fps">
              Frame Rate
            </span>
            <span className="text-white">60 fps</span>
          </div>
          <div className="flex items-center justify-between text-sm">
            <span className="text-muted" title="Video bitrate — higher is better quality at larger file size">
              Bitrate
            </span>
            <span className="text-white">8 Mbps</span>
          </div>
        </div>
        <p className="text-xs text-gray-500 mt-3">
          MP4/H.264 plays everywhere but produces larger files than WebM; 60 fps captures full
          display motion; 8 Mbps is a good 1080p balance. Recording runs in real time — a
          3-minute track takes about 3 minutes.
        </p>
        <div className="flex justify-end gap-3 mt-6">
          <button
            onClick={onClose}
            className="px-4 py-2 rounded-lg bg-gray-700 hover:bg-gray-600 text-white text-sm font-medium transition-colors"
          >
            Cancel
          </button>
          <button
            onClick={onStartRecording}
            className="px-4 py-2 rounded-lg bg-violet-600 hover:bg-violet-500 text-white text-sm font-medium transition-colors"
          >
            Start Recording
          </button>
        </div>
      </div>
    </div>
  );
}
