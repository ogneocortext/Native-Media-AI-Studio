# Open Source VST3 Plugin Collection for Native Media AI Studio

This document lists recommended open-source VST3 plugins that work well with the VST Host in Native Media AI Studio. These plugins are free, open-source, and cover a wide range of audio processing needs for music production.

## Installation

1. Download the VST3 plugin from the project's GitHub releases or official website
2. Install to one of these standard VST3 locations:
   - `C:\Program Files\VST3` (system-wide)
   - `C:\Program Files (x86)\VST3` (32-bit plugins)
   - `C:\Program Files\Common Files\VST3` (shared)
   - `%USERPROFILE%\Documents\VST3` (user-specific)
3. Click "Scan VST3" in the VST Host page to discover new plugins

## Recommended Open Source VST3 Plugins

### Effects

#### 1. **Airwindows** (by Chris Johnson)
- **Repository**: https://github.com/airwindows/airwindows
- **License**: MIT
- **Description**: Huge collection of unique, characterful audio plugins
- **Notable plugins**: Console, Desk, Tube, Tape, various EQs and compressors
- **Categories**: Effects, Dynamics, EQ, Saturation

#### 2. **Surge Synthesizer** (Effects section)
- **Repository**: https://github.com/surge-synthesizer/surge
- **License**: GPL-3.0
- **Description**: Powerful hybrid synthesizer with excellent built-in effects
- **Effects**: Filter, Delay, Reverb, Distortion, EQ, Compressor
- **Categories**: Synth, Effects

#### 3. **Vital** (by Matt Tytel)
- **Repository**: https://github.com/VitalAudio/Vital
- **License**: GPL-3.0
- **Description**: Spectral warping wavetable synthesizer with high-quality effects
- **Effects**: Filter, Delay, Reverb, Distortion, Compressor, EQ
- **Categories**: Synth, Effects

#### 4. **DISTRHO Plugin Collection**
- **Repository**: https://github.com/DISTRHO/DPF
- **License**: Various (mostly LGPL/GPL)
- **Description**: Port of many classic Linux VST plugins to cross-platform
- **Notable**: MVerb (reverb), 3BandEQ, PingPongPan, etc.
- **Categories**: Effects, Dynamics, EQ, Reverb

#### 5. **TAL-NoiseMaker** (by TAL Software)
- **Repository**: https://github.com/TAL-Software/TAL-NoiseMaker
- **License**: GPL-3.0
- **Description**: Virtual analog synthesizer with built-in effects
- **Effects**: Filter, Delay, Reverb, Chorus
- **Categories**: Synth, Effects

#### 6. **HybridReverb2** (by Hans Peter)
- **Repository**: https://github.com/hybridreverb2/hybridreverb2
- **License**: GPL-3.0
- **Description**: High-quality convolution/algorithmic hybrid reverb
- **Categories**: Reverb

#### 7. **OTT** (by Steve Duda / Xfer Records - Community port)
- **Repository**: https://github.com/vladg/soundforge
- **License**: GPL-3.0
- **Description**: Multiband compressor (OTT - Over The Top)
- **Categories**: Dynamics, Multiband Compression

#### 8. **Rough Rider 3** (by Audio Damage - Community port)
- **Repository**: https://github.com/audiodamage/RoughRider3
- **License**: GPL-3.0
- **Description**: Modern compressor with vintage character
- **Categories**: Dynamics, Compression

### Instruments

#### 1. **Surge Synthesizer**
- **Type**: Hybrid wavetable/subtractive/FM synthesizer
- **Features**: 3 oscillators, multiple filter types, extensive modulation
- **Presets**: 1000+ factory presets

#### 2. **Vital**
- **Type**: Spectral warping wavetable synthesizer
- **Features**: 3 oscillators, spectral warping, high-quality filters
- **Presets**: 250+ factory presets

#### 3. **Dexed** (FM Synthesizer)
- **Repository**: https://github.com/asb2m10/dexed
- **License**: GPL-3.0
- **Description**: Yamaha DX7 compatible FM synthesizer
- **Features**: 6 operators, 32 algorithms, SysEx import/export

#### 4. **OB-Xd** (by discoDSP)
- **Repository**: https://github.com/discopd/OB-Xd
- **License**: GPL-3.0
- **Description**: Oberheim OB-X emulation
- **Features**: 2 oscillators, 12dB/oct filter, unison

#### 5. **Tyrell N6** (by u-he - Community port)
- **Repository**: https://github.com/u-he/TyrellN6
- **License**: GPL-3.0
- **Description**: Virtual analog synthesizer
- **Features**: 2 oscillators, dual filter, modulation matrix

### Utility

#### 1. **Plugin Doctor** (by Vlad Gorbachev)
- **Repository**: https://github.com/vladg/plugin-doctor
- **License**: GPL-3.0
- **Description**: Plugin analyzer - measure frequency response, phase, etc.
- **Use case**: Debugging plugin chains

#### 2. **VST3 SDK Samples** (by Steinberg)
- **Repository**: https://github.com/steinbergmedia/vst3sdk
- **License**: BSD-3-Clause
- **Description**: Reference implementations and test plugins
- **Use case**: Testing VST3 host compatibility

## Quick Start Recommendations

### For Retrowave/Synthwave Production
1. **Surge** - Leads, pads, basses
2. **Vital** - Modern wavetable sounds
3. **Airwindows Console/Desk** - Mix bus character
4. **Airwindows Tape** - Saturation
5. **HybridReverb2** - Lush reverbs
6. **OTT** - Multiband compression for drums

### For Chiptune/Retro Production
1. **Dexed** - FM synthesis (Genesis/YM2612 style)
2. **Surge** - PSG/Noise emulation
3. **Airwindows** - Lo-fi effects (bitcrusher, downsampler)
4. **Dexed** - Authentic DX7 sounds

### For Modern Electronic Production
1. **Vital** - Cutting-edge wavetable synthesis
2. **Surge** - Versatile hybrid synthesis
4. **Airwindows** - Character EQs and compressors
5. **HybridReverb2** - Professional reverb
5. **OTT** - Aggressive multiband compression

## VST Host Tips

1. **Chain Order Matters**: Typical chain order: EQ → Compression → Saturation → Modulation → Delay → Reverb
2. **Gain Staging**: Keep levels around -18dBFS to -12dBFS for best plugin behavior
3. **Oversampling**: Enable 2x or 4x oversampling on plugins that support it for better quality
4. **Latency Compensation**: The VST Host automatically compensates for plugin latency
5. **Preset Management**: Save presets per-plugin for quick recall

## Troubleshooting

### Plugin Not Showing Up
1. Ensure plugin is VST3 format (`.vst3` folder)
2. Check it's in a standard VST3 path
3. Click "Scan VST3" button
4. Restart the backend if needed

### Plugin Crashes
1. Try disabling oversampling
2. Check sample rate compatibility (44.1kHz/48kHz/96kHz)
3. Try different block sizes (128/256/512/1024)
4. Check plugin compatibility with Windows

### High CPU Usage
1. Reduce oversampling
2. Increase block size
4. Freeze/bounce tracks with heavy plugin chains
5. Disable unused plugins in chain

## Contributing

Found a great open-source VST3 plugin not listed here? Please contribute by:
1. Adding to this document
2. Testing with the VST Host
3. Sharing preset chains for specific genres

## License Compliance

All plugins listed are open-source with permissive licenses (MIT, GPL, LGPL, BSD). Please respect individual plugin licenses when using in commercial projects. Some GPL plugins may require your project to be open-source if you distribute modified versions.

---

*Last Updated: 2026*
*Native Media AI Studio VST Host Integration*