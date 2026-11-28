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
            <span className="text-muted">Format</span>
            <span className="text-white">MP4 (H.264)</span>
          </div>
          <div className="flex items-center justify-between text-sm">
            <span className="text-muted">Frame Rate</span>
            <span className="text-white">60 fps</span>
          </div>
          <div className="flex items-center justify-between text-sm">
            <span className="text-muted">Bitrate</span>
            <span className="text-white">8 Mbps</span>
          </div>
        </div>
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
