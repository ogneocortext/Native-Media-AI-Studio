// Core
export { getApiBase, withDirectBackendFallback } from "./core";
export type {
  HealthStatus,
  AdapterHealth,
  AggregateHealth,
  FFmpegBinaryStatus,
  AdapterDetail,
  ServiceStatus,
  SystemHealth,
} from "./core";

// Jobs
export {
  fetchJobs,
  fetchJob,
  fetchQueueStats,
  createJob,
  cancelJob,
  retryJob,
  deleteJob,
  clearCompletedJobs,
  clearFailedJobs,
} from "./jobs";
export type { Job, QueueStats } from "./jobs";

// Health
export { ping, healthCheck, getSystemHealth, getServiceStatus } from "./health";

// Settings
export { getSettings, updateSettings, testServiceConnection } from "./settings";
export type { AppSettings, TestConnectionResult } from "./settings";

// Generation
export {
  generateVideo,
  getGenerationResult,
  getGenerationProgress,
  getGenerationPreview,
  generateImage,
  queueImageJob,
} from "./generation";
export type {
  VideoGenerationResponse,
  GenerationResultResponse,
  GenerationProgressResponse,
  GenerationPreviewResponse,
} from "./generation";

// Audio
export {
  uploadAudioFile,
  separateAudioStems,
  getAudioStems,
  separateAudioFile,
  getStemsStatus,
  getAnalysis,
  ensureAnalysis,
  getCudaStatus,
  analyzeAudio,
  analyzeAudioCuda,
  getAnalysisResult,
  getTimingMetadata,
  listAudioFiles,
  getAvailableAudioBackends,
  getAnalysisSummary,
  analyzeAllPending,
  transcribeAudio,
  getTranscription,
  getLyricsForTrack,
  saveLyricsForTrack,
  deleteLyricsForTrack,
  importLRC,
  exportLRC,
  getTracksWithLyrics,
  getLyricsByFilename,
  renameAudioFile,
  trimAudioFile,
  extractVideoAudio,
  generateVideoSection,
  generateKineticVideo,
  getStemsAnalysis,
  enhanceStems,
  dereverbStem,
  measureMasterLoudness,
  masterAudio,
  MASTER_TARGETS,
  MASTER_FINISH_PRESETS,
  MASTER_ENGINE_PRESETS,
} from "./audio";
export type {
  AudioUploadResponse,
  StemSeparationResponse,
  AudioStemsResponse,
  StemsStatusResponse,
  StemsAnalysisResponse,
  AudioAnalysisResult,
  EnsureAnalysisResponse,
  TimingMetadata,
  AudioBackendsResponse,
  LyricLine,
  TranscriptionResult,
  TrimRange,
  TrimAudioResponse,
  ExtractAudioResponse,
  VideoGenerateRequest,
  VideoGenerateResponse,
  KineticVideoRequest,
  KineticVideoResponse,
  EnhanceStemsParams,
  EnhanceStemsResponse,
  DereverbStemResponse,
  MasterTarget,
  MasterMeasureResponse,
  MasterRequest,
  MasterApplied,
  MasterResponse,
} from "./audio";

// Remix / mashup
export {
  getRemixSources,
  probeRemixTrack,
  draftRemixFromPrompt,
  previewRemix,
  previewRemixAudio,
  startBuildRemix,
  awaitRemixJob,
  cancelRemixJob,
  RemixCancelledError,
  startEnhanceRemix,
  enhanceRemix,
  getRemixJob,
  listRemixJobs,
  listRemixes,
  getTrackLineage,
  listRemixVersions,
  remixFileUrl,
  type RemixVersion,
  STEM_NAMES,
} from "./remix";
export type {
  RemixSource,
  RemixProbe,
  RemixLayerSpec,
  RemixSlotSpec,
  RemixRecipeSpec,
  RemixRecipeRoundTrip,
  RemixPreview,
  RemixPreviewAudio,
  RemixDraft,
  RemixBuildResult,
  RemixSummary,
  RemixLineageEntry,
  RemixTrackLineage,
  RemixEnhanceResult,
  RemixJobAccepted,
  RemixJobStatus,
  StemName,
} from "./remix";

// Logs
export {
  getLogInfo,
  getLogContent,
  clearLogs,
  getLogAnalyticsErrors,
  getLogAnalyticsEvents,
  getLogTraffic,
  getLogPresence,
  getPresenceJournal,
  getLogAnalyticsSummary,
  getLogAnalyticsTrends,
  getLogAnalyticsPatterns,
  ingestLogsForAnalytics,
  cleanupLogAnalytics,
} from "./logs";
export type {
  LogInfo,
  LogContent,
  LogAnalyticsSummary,
  LogAnalyticsTrendPoint,
  LogAnalyticsPatterns,
  LogAnalyticsErrorPattern,
  LogAnalyticsErrors,
  LogAnalyticsEvent,
  LogTrafficEntry,
  PresencePerson,
  PresenceRoster,
  PresenceJournalEntry,
} from "./logs";

// Data persistence
export {
  getPrompts,
  savePrompt,
  recordPromptUse,
  togglePromptFavorite,
  deletePrompt,
  getAIVisuals,
  saveAIVisual,
  getSessions,
  createSession,
  getPreferences,
  setPreference,
  fetchTracks,
  saveGeneratedScene,
  cleanupIncompleteScenes,
  listSavedScenes,
  getPromptHistory,
  savePromptVersion,
  getPromptChain,
  deletePromptVersion,
} from "./data";
export type {
  StoredPrompt,
  AIVisualRecord,
  GenerationSession,
  APITrack,
  PromptHistoryEntry,
} from "./data";

// Database admin (inventory, health, maintenance)
export {
  getDatabaseOverview,
  getDatabaseTable,
  getDatabaseSchema,
  checkDatabaseIntegrity,
  runDatabaseMaintenance,
  maintenanceDetailNumber,
  DEFAULT_KEEP_DAYS,
} from "./database";
export type {
  DatabaseOverview,
  DatabaseTableSummary,
  DatabaseTableDetail,
  DatabaseColumnInfo,
  DatabaseIndexInfo,
  DatabaseSchema,
  DatabaseMigrationInfo,
  DatabaseIntegrityResult,
  DatabaseMaintenanceResult,
  DatabaseMaintenanceAction,
} from "./database";

// GPU / 3D
export {
  getGPUSnapshot,
  getGoGpuSnapshot,
  getGPUProcesses,
  getGPUHistory,
  getGPUStats,
  clearGPUHistory,
  get3DStatus,
  generate3D,
  generate3DFromImage,
  generate3DFromImagePipeline,
} from "./gpu-3d";
export type { GPUSnapshot, GPUProcessInfo, GPUHistoryPoint } from "./gpu-3d";

// Vision
export { visionOCR, analyzeVisualizer } from "./vision";

// Native open (Blender / Unity)
export { openInBlender, openInUnity, getNativeOpenStatus, getFFmpegStatus } from "./native";
export type { FFmpegProcessInfo } from "./native";

// Media inspection
export {
  probeMedia,
  getMediaLoudness,
  getMediaWaveform,
  extractThumbnailAtTime,
  regenerateAudioCover,
} from "./media";
export type {
  MediaProbeResponse,
  LoudnessResponse,
  WaveformResponse,
  ThumbnailAtTimeRequest,
  ThumbnailAtTimeResponse,
  RegenerateCoverResponse,
} from "./media";

// Media Library organization (favorites, collections, tags, trash)
export {
  listMediaFavorites,
  isMediaFavorite,
  toggleMediaFavorite,
  listCollections,
  createCollection,
  getCollectionDetail,
  updateCollection,
  deleteCollection,
  listCollectionItems,
  addItemToCollection,
  removeItemFromCollection,
  listItemCollections,
  listTags,
  createTag,
  listTagItems,
  listItemTags,
  listItemOrganization,
  addItemTag,
  removeItemTag,
  setItemTags,
  bulkAddItemTag,
  moveItemToTrash,
  listTrash,
  restoreFromTrash,
  purgeFromTrash,
  emptyTrash,
  setNsfwFlag,
} from "./media_library";
export type {
  Collection,
  CollectionDetail,
  Tag,
  TrashItem,
  FavoriteToggleResponse,
  CreateCollectionRequest,
  CreateTagRequest,
  SetItemTagsRequest,
  BulkAddTagResponse,
  MoveToTrashRequest,
  ItemOrganization,
  NsfwFlagResponse,
} from "./media_library";

// Diagnostics
export {
  getDiagnostics,
  getSystemDiagnostics,
  getMemoryDiagnostics,
  cleanupSystemMemory,
  getLoadedModels,
  checkService,
  getJobTypes,
} from "./diagnostics";
export type { MemoryDiagnostics, DiagnosticsModelsResponse } from "./diagnostics";

// Ollama
export {
  getOllamaModels,
  getUnifiedModels,
  getTaskModelRoutes,
  ollamaEngineStatus,
  getBenchmarkResults,
  getHardwareBenchmarks,
  runBenchmark,
  getBestBenchmarkModel,
  getCodingBenchmarkResults,
  runCodingBenchmark,
  getBestCodingModel,
  ollamaChat,
  ollamaChatStream,
  parseOllamaStream,
  ollamaGenerate,
  pullOllamaModel,
  deleteOllamaModel,
  getLoadedOllamaModels,
  generateVisualizerPreset,
  generateVisualizerPresetAtomic,
  embedText,
} from "./ollama";
export type {
  OllamaModel,
  UnifiedModel,
  TaskModelRoute,
  ChatMessage,
  ToolDefinition,
  OllamaBenchmarkResult,
  HardwareBenchmarkSummary,
  HardwareBenchmarkRun,
  HardwareBenchmarkMetrics,
  CodingBenchmarkTaskResult,
  CodingBenchmarkResult,
  AIGeneratedPreset,
  EmbedTextResponse,
} from "./ollama";

// Sub-agent (local Qwen agent via Ollama)
export {
  runSubAgentTask,
  cancelSubAgentTask,
  getSubAgentTaskStatus,
  listSubAgentTasks,
  subscribeToSubAgentSSE,
} from "./sub-agent";
export type {
  SubAgentTask,
  SubAgentRunRequest,
  SubAgentRunResponse,
  SubAgentEvent,
} from "./sub-agent";

// Retrieval (hybrid BM25 + vector search with local reranking)
export { getRetrievalStatus, indexRetrieval, searchRetrieval } from "./retrieval";
export type {
  RetrievalStatus,
  RetrievalIndexRequest,
  RetrievalIndexResponse,
  RetrievalSearchResponse,
  RetrievalSearchResult,
} from "./types";

// Integrations
export {
  getComfyUIStatus,
  startComfyUI,
  stopComfyUI,
  interruptComfyUI,
  cancelComfyUI,
  restartComfyUI,
  updateComfyUI,
  getPocketTTSStatus,
  startPocketTTS,
  stopPocketTTS,
  getZonosTTSStatus,
  startZonosTTS,
  stopZonosTTS,
  getIntegrationStatus,
  getAtomicChatStatus,
  getVRAMStatus,
  getModelsStatus,
  getMusicVideoStyles,
  getWorkflowTemplates,
  upscaleImage,
} from "./integrations";
export type {
  ComfyUIStatus,
  ComfyUIStartResponse,
  ComfyUIStopResponse,
  ComfyUIUpdateResponse,
  PocketTTSStatus,
  PocketTTSStartResponse,
  PocketTTSStopResponse,
  ZonosTTSStatus,
  ZonosTTSStartResponse,
  ZonosTTSStopResponse,
  IntegrationStatus,
  AtomicChatStatus,
  VRAMStatus,
  UpscaleResponse,
} from "./integrations";

// MCP + HyperFrames
export {
  fetchMCPContext,
  updateMCPContext,
  compileStoryboard,
  getHyperFramesAudioPayload,
  getHyperFramesStatus,
  getHyperFramesExamples,
  launchHyperFramesPreview,
  renderHyperFramesComposition,
} from "./mcp-hyperframes";
export type {
  MCPContext,
  CompileStoryboardRequest,
  CompileStoryboardResponse,
  HyperFramesAudioPayload,
  HyperFramesStatus,
} from "./mcp-hyperframes";

// MCP Skills (agent tool discovery and execution)
export {
  skillsList,
  skillsGet,
  skillsReadFile,
  toolsList,
  executeTool,
  skillToToolDefinition,
  type SkillInfo,
  type SkillContent,
  type ToolInfo,
  type ExecuteToolRequest,
  type ExecuteToolResponse,
} from "./mcp-skills";
export {
  runAgentLoop,
  runAgentTask,
  selectModel,
  type AgentLoopResult,
  type AgentTurn,
  type AgentLoopOptions,
} from "./agent-loop";

// Video render + export matrix + lip-sync
export { getRenderEngines, renderClip, buildExportMatrix, lipsyncClip } from "./video-render";
export type {
  RenderEngineInfo,
  RenderResponse,
  MatrixArtifact,
  ExportMatrixResponse,
  LipSyncRequest,
  LipSyncResponse,
} from "./video-render";

// Image processing (ACE-Step bridge)
// All functionality is now accessed directly via app/api/image-processing endpoints.
// TypeScript types are defined inline in the image-processing module.

// Docs
export { searchDocs, getDocsBootstrap, getProjectStructure } from "./docs";

// Unity control
export {
  getUnityStatus,
  listUnityCommands,
  sendUnityCommand,
  captureUnityScene,
  listUnityShaders,
  getUnityShaderProperties,
  getUnityMaterialProperties,
  setUnityMaterialProperties,
  syncUnityAudioFrame,
  buildUnityAudioFrameProperties,
} from "./unity";
export type { UnityStatus, UnityCommandResult, UnityCommandInfo } from "./unity";

// ComfyUI run performance tracking
export {
  recordComfyuiRunTime,
  fetchComfyuiRunTimes,
  fetchComfyuiPerformanceStats,
} from "./comfyuiPerformance";
export type {
  ComfyUIRunRecord,
  ComfyUIRunHistoryResponse,
  ComfyUIPerformanceStats,
} from "@shared/types";
