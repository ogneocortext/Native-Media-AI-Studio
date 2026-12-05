/**
 * Shared TypeScript types for Native Media AI Studio
 * Generated from Pydantic models - Single source of truth for frontend-backend contracts
 */

// ============================================================================
// Enums
// ============================================================================

export enum JobStatus {
  PENDING = "pending",
  QUEUED = "queued",
  RUNNING = "running",
  COMPLETED = "completed",
  FAILED = "failed",
  CANCELLED = "cancelled",
  RETRYING = "retrying",
  DEAD = "dead",
}

export enum JobType {
  IMAGE_GENERATION = "image_generation",
  MUSIC_VIDEO = "music_video",
  MUSIC_VIDEO_PREVIEW = "music_video_preview",
  AUDIO_ANALYSIS = "audio_analysis",
  VISUALIZER = "visualizer",
  SCENE_RENDER = "scene_render",
  NARRATIVE_VIDEO = "narrative_video",
  STORYBOARD_GENERATION = "storyboard_generation",
  COMFYUI_WORKFLOW = "comfyui_workflow",
  AUDIO_FEATURE_EXTRACTION = "audio_feature_extraction",
  LIPSYNC = "lip_sync",
  VOICE_SYNTHESIS = "voice_synthesis",
  REMIX_BUILD = "remix_build",
  REMIX_ENHANCE = "remix_enhance",
  REMOTION_RENDER = "remotion_render",
}

export enum AdapterStatus {
  CONNECTED = "connected",
  DISCONNECTED = "disconnected",
  ERROR = "error",
}

export enum ServiceHealth {
  HEALTHY = "healthy",
  DEGRADED = "degraded",
  OFFLINE = "offline",
}

// ============================================================================
// Job Models
// ============================================================================

export interface JobStep {
  name: string;
  status: "pending" | "running" | "completed" | "failed";
  progress: number; // 0–1 within this step
  message?: string;
  started_at?: string | null;
  completed_at?: string | null;
}

export interface Job {
  id: string;
  job_type: JobType;
  status: JobStatus;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  progress: number;
  message: string;
  error: string | null;
  result: Record<string, unknown> | null;
  params: Record<string, unknown>;
  output_path: string | null;
  retry_count: number;
  max_retries: number;
  steps: JobStep[] | null;
  cutoff_seconds: number | null;
  cutoff_at: string | null;
  // Computed fields
  is_active: boolean;
  is_terminal: boolean;
  has_error: boolean;
  duration_seconds: number | null;
  seconds_until_cutoff: number | null;
  is_overdue: boolean;
  can_retry: boolean;
  can_cancel: boolean;
}

export interface JobCreateRequest {
  job_type: JobType;
  params: Record<string, unknown>;
  max_retries: number;
  cutoff_seconds?: number;
}

export interface JobUpdateRequest {
  status?: JobStatus;
  progress?: number;
  message?: string;
  error?: string;
  result?: Record<string, unknown>;
}

export interface QueueStats {
  total_jobs: number;
  pending: number;
  queued: number;
  running: number;
  retrying: number;
  completed: number;
  failed: number;
  cancelled: number;
  // Computed fields
  active_jobs: number;
  terminal_jobs: number;
  success_rate: number;
  is_healthy: boolean;
}

export interface QueueMetrics {
  stats: QueueStats;
  queue_depth: number;
  current_job_id: string | null;
  current_job_type: string | null;
  current_job_started_at: string | null;
  processing_rate_per_min: number;
  avg_wait_seconds: number;
  avg_duration_seconds: number;
  dead_letter_count: number;
  dead_letter_sample: Array<Record<string, unknown>>;
}

export interface AdapterHealth {
  status: ServiceHealth;
  url: string;
  response_time_ms?: number;
  error?: string;
}

export interface HealthResponse {
  status: ServiceHealth;
  backend: "online" | "offline";
  adapters: Record<string, AdapterHealth>;
  overall: "healthy" | "degraded";
}

export interface SystemHealth {
  status: ServiceHealth;
  timestamp: string;
  platform: string;
  platform_version: string;
  cpu: CpuInfo;
  memory: MemoryInfo;
  disk: DiskInfo;
}

export interface CpuInfo {
  usage_percent: number;
  count: number;
  count_logical: number;
}

export interface MemoryInfo {
  total_gb: number;
  available_gb: number;
  used_gb: number;
  percent: number;
}

export interface DiskInfo {
  total_gb?: number;
  free_gb?: number;
  percent?: number;
  error?: string;
}

export interface ResourceWarning {
  type: "memory" | "vram" | "disk";
  level: "warning" | "critical";
  message: string;
  current_value: number;
  threshold: number;
  unit: string;
}

// ============================================================================
// Output Files
// ============================================================================

export interface OutputFile {
  filename: string;
  path: string;
  relative_path: string;
  file_type: "image" | "video" | "audio" | "other" | "3d";
  size_bytes: number;
  created_at: string;
  modified_at?: string;
  cover_image?: string;
  has_cover?: boolean;
  duration_seconds?: number | null;
  loudness_lufs?: number | null;
  waveform?: number[] | null;
  metadata: Record<string, unknown> | null;
  job_id: string | null;
}

export interface OutputsResponse {
  outputs: OutputFile[];
  total: number;
  images_count: number;
  videos_count: number;
  audio_count: number;
  models_3d_count: number;
}

// ============================================================================
// Real-Time Events (SSE — canonical; WebSocket types kept for compat)
// ============================================================================
// Legacy alias: keep WebSocketMessage name for backward compat
export interface WebSocketMessage {
  type: string;
  data: unknown;
  timestamp: string;
}

export interface JobEvent extends WebSocketMessage {
  type:
    | "job.queued"
    | "job.started"
    | "job.progress"
    | "job.completed"
    | "job.failed"
    | "job.cancelled";
  data: { job: Job };
}

export interface HealthEvent extends WebSocketMessage {
  type: "system.health_changed";
  data: HealthResponse;
}

export interface ResourceWarningEvent extends WebSocketMessage {
  type: "system.resource_warning";
  data: ResourceWarning;
}

export interface QueueUpdateEvent extends WebSocketMessage {
  type: "queue_update";
  data: QueueStats;
}

// ============================================================================
// Port Configuration
// ============================================================================

export interface PortConfig {
  backend_url: string;
  backend_port: number;
  frontend_port: number;
  video_editor_port?: number;
  comfyui_port?: number;
  comfyui_url?: string;
  ollama_port?: number;
  ollama_url?: string;
  atomic_chat_port?: number;
  atomic_chat_url?: string;
  events_url: string;
  sse_url: string;
  ws_port: number;
  ws_url: string;
  dashboard_port: number;
  dashboard_url: string;
  // Go sidecars (ports.json stores these as *_url; the port is derived).
  go_dashboard_port?: number;
  go_media_port?: number;
  go_worker_port?: number;
  go_gateway_port?: number;
  go_ports_port?: number;
  go_watcher_port?: number;
  go_mcp_port?: number;
  go_gpu_port?: number;
  go_dashboard_url?: string;
  go_media_url?: string;
  go_worker_url?: string;
  go_gateway_url?: string;
  go_ports_url?: string;
  go_watcher_url?: string;
  go_mcp_url?: string;
  go_gpu_url?: string;
}

// ============================================================================
// API Responses
// ============================================================================

export interface ApiResponse<T> {
  success: boolean;
  data?: T;
  error?: string;
}

export interface JobsListResponse {
  jobs: Job[];
  stats: QueueStats;
}

// ============================================================================
// ComfyUI Run Performance Tracking
// ============================================================================

export interface ComfyUIRunRecord {
  id: string;
  prompt_id: string;
  workflow_type: string;
  model_name: string;
  model_variant: string;
  seed: number;
  steps: number;
  cfg: number;
  width: number;
  height: number;
  num_frames: number;
  fps: number;
  duration_seconds: number;
  comfyui_execution_time: number;
  queue_time_seconds: number;
  status: string;
  error_message: string;
  created_at: string;
}

export interface ComfyUIRunHistoryResponse {
  runs: ComfyUIRunRecord[];
  count: number;
  limit: number;
  offset: number;
}

export interface ComfyUIPerformanceStats {
  days: number;
  total_count: number;
  avg_duration_seconds: number;
  min_duration_seconds: number;
  max_duration_seconds: number;
  p95_duration_seconds: number;
  per_model: Array<{
    model_name: string;
    count: number;
    avg_duration_seconds: number;
    min_duration_seconds: number;
    max_duration_seconds: number;
  }>;
  per_workflow_type: Array<{
    workflow_type: string;
    count: number;
    avg_duration_seconds: number;
  }>;
}
