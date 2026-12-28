"""Audio tooling for the Native Media AI Studio.

Public surface:
    analyze_and_sync   - Beat-synced animation data for Unity
    audio_agent_profile - Agent-facing audio profile (mood, scene fit, EQ preset)
    audio_analysis_agent - REST client for the backend audio analysis API
    audio_analysis_demo - Demo of shared tools.lib.audio helpers
    audio_export - MIDI / OSC / JSON feature export
    audio_fingerprinting - Chromaprint acoustic fingerprint duplicate detection
    beat_grid_ab - Beat-grid A/B comparison across backends
    export_spectral_timeline - Dense frame-accurate spectral timeline
    musetalk_run - MuseTalk v1.5 CLI wrapper for lip-sync
    normalize_audio_filenames - Content-addressed filename normalization
    rename-analysis-cache - Readable names for cached analysis files
    repair-audio-db - Repair audio_files rows with stale paths
    structure_analysis - Legacy structure analysis (deprecated, use audio_agent_profile)

Legacy:
    structure_analysis is deprecated in favor of audio_agent_profile, which
    covers the same key/section/mood/genre analysis with a simpler function
    API and no async requirement.
"""
