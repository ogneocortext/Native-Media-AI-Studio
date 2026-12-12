---
tags:
  - creative
aliases:
  - Artist Machinery Study: Method and the GUNSHIP Worked Example
cssclasses:
  - creative-guide
date: 2026-12-11
type: synthesis
---

> [!info] Purpose
> A repeatable method for studying a reference artist and extracting transferable production machinery — not imitation of a song, but the evidenced traits underneath the sound — ending in a paste-ready generation package whose every descriptor traces to a graded source. The GUNSHIP study (2026-12-05) is the worked example throughout.

---

## The method

1. **Pick several tracks, not one.** A trait counts as machinery only when it shows up in at least two songs or is stated by the artist directly. One-song traits are that song, not the artist.
2. **Measure what you can yourself.** Run the house analysis pipeline (librosa: tempo, key candidates, spectral balance, drift) on legally obtained audio. Your own measurement outranks every database.
3. **Collect published data separately and label it.** Tempo/key aggregators (SongBPM, Tunebat, Chordify) agree on tempo almost everywhere and argue about key; record the disagreement instead of picking a winner.
4. **Grade every production claim by source.** Primary (artist or manufacturer interview) > Credits (album/Discogs/Bandcamp) > Review (published criticism) > Database > Aggregator/fan. A claim enters the package only at its grade, and single-source claims are marked indicative.
5. **Write down what stayed unverified.** Blocked measurements, unnamed gear, disputed keys. A study that hides its gaps produces prompts built on guesses.
6. **Build the style string last.** Each descriptor must name its evidence (see the mapping in the worked example). If a descriptor cannot point at a finding, it comes out.
7. **Aim the machinery at an original premise.** The study feeds a new song with its own subject; the artist supplies the engine, never the content.

## Worked example: GUNSHIP (measured 2026-12-05)

### Measured facts (house pipeline)

| Track | Tempo | Key candidates (top 2) | Duration | RMS |
|---|---|---|---|---|
| Run Like Hell (Instrumental) | **143.6 BPM**, no drift | **C major** (r 0.90), G major (0.74) | 4:44 | −12.0 dBFS |
| Tech Noir | **86.1 BPM**, no drift | **B♭ major** (r 0.79), C minor (0.71) | 5:19 | −12.9 dBFS |
| Tech Noir 2 | not measured (audio blocked) | — | 5:25 (instrumental, per Bandcamp) | — |

- **Grid-locked tempo:** identical tempo in both halves of both measured tracks (drift 0.0 BPM). Sequenced, clock-locked production, not a live band.
- **Bass-heavy balance:** the 20–120 Hz band carries 53.4% of Run Like Hell's energy and 49.3% of Tech Noir's; presence (2–8 kHz) is ~4% and air under 1.5%. A dark, low-end-first mix — vintage warmth over modern brightness.
- **Tech Noir's key ambiguity is real:** measurement ranks B♭ major first, C minor second, mirroring the published dispute (B♭ major vs G minor vs C minor across databases). The safe fact is the chord family: B♭–F–Cm–E♭–Gm.
- Loudness figures describe platform encodes, not studio masters; tempo, key, duration, and spectral balance are the reliable outputs.

### Published data (database grade)

| Track | Published tempo | Published key | Agreement |
|---|---|---|---|
| Tech Noir | 86 BPM (all sources) | B♭ major vs G minor vs C minor | Tempo solid; key disputed |
| Tech Noir 2 | 130 BPM (all sources) | B♭ major vs G minor | Tempo solid |
| Dark All Day | 134–135 BPM | B♭ minor (all sources) | Strong. Chords: B♭m–G♭–D♭–E♭m |
| Monster In Paradise | 162 BPM (Tunebat) | B minor (Tunebat) | Single-source; indicative |
| Run Like Hell | 143 BPM | C major | Confirmed by measurement (143.6, C major) |

Catalog tendency (aggregator grade, 38 tracks): tempos span roughly 72–174 BPM; the most common key is E minor; headline tracks cluster in flat keys at the slow end.

### Production traits (graded)

- **Prophet 12 is the backbone of the debut** — "literally on every single track on the first GUNSHIP record," arps and aggressive bass (Dan Haigh, Sequential artist page). **(Primary)**
- **Layered dual-arpeggiator patches are the signature technique:** a double-layered patch, each layer's arpeggiator at a different clock division, arp mode, and octave range, through big reverb and delay. The single most specific, stealable fact in the study. **(Primary)**
- **Prophet 6 is the second cornerstone** (Haigh, Sequential and Audeze interviews). Pads run wide and modern-analog: UDO Super 6 binaural pads are Haigh's stated favorite. **(Primary)**
- **Drums are machines played melodramatically** — drum-machine patterns that stay true to rock influence rather than an EDM trajectory (Cubed3, Sputnikmusic). Live drums enter for bombast (Dave Lombardo on Monster In Paradise). No source names a specific drum machine model; never put one in a prompt on this evidence. **(Review + Credits)**
- **Synth bass is a lead element,** corroborated by the measured ~50% sub-band energy share. **(Primary + Measured)**
- **Saxophone is a featured soloist, not a garnish:** Tim Cappello solos on the Dark All Day title track and across Unicorn, placed in the emotional-peak slot a guitar solo would occupy in a rock track. **(Primary + Review)**
- **Arrangement habits:** spoken narration intros (John Carpenter on Tech Noir and its sequel), half-time final choruses (Taste Like Venom), rock song forms at 4:43–5:30 durations, concepts led by visuals from the top. **(Primary + Review)**
- **Mixing:** Carl Bown mixes all three albums at Tree House Studios — a rock/metal producer, which fits the non-EDM structure choices. **(Credits)**
- **Guitar is a supporting texture and structural influence,** not a documented headline voice; the synth stack and sax carry the identifiable sound. **(Mixed, partly inference — labeled)**

### The style string, with its evidence

```
instrumental synthwave, darksynth, cinematic analog synth score, layered interlocking synth arpeggios, lush wide binaural synth pads, aggressive analog synth bass, punchy drum machine, reverb-drenched melodramatic drums, rock song structure, soaring saxophone solo, half-time breakdown, neon-noir night drive atmosphere, VHS warmth, 130 BPM, B-flat minor
```

- *layered interlocking synth arpeggios* — the dual-arpeggiator Prophet 12 patches (Primary)
- *lush wide binaural synth pads* — UDO Super 6 binaural pads (Primary)
- *aggressive analog synth bass* — Prophet 12 bass role (Primary) + measured sub-band share (Measured)
- *punchy drum machine, reverb-drenched melodramatic drums* — Reviews (Cubed3, Sputnikmusic)
- *rock song structure* — the critical consensus on the band's contribution to synthwave
- *soaring saxophone solo* — Cappello's featured solos (Primary + Review)
- *half-time breakdown* — Taste Like Venom's documented half-time final chorus (Review)
- *130 BPM, B-flat minor* — the Tech Noir 2 / Dark All Day axis. Evidenced swap points: **86 BPM** (Tech Noir slow burn, measured), **143 BPM in C major** (Run Like Hell drive, measured), **162 BPM** (Monster In Paradise bombast, single-source published)

### What stayed unverified

- Tech Noir 2 by our own measurement (platform blocked the audio); its 130 BPM / B♭ major rest on databases only.
- Any specific drum machine model — none named in any source found.
- Monster In Paradise's 162 BPM / B minor — one database, not cross-checked.
- Tech Noir's exact key — genuinely disputed in print; the chord family is the safe fact.
- Track-level guitar parts — structurally implied, thinly documented.

## Related
- [[artist-machinery-study-bassnectar-2026]] :see-also — Artist Machinery Study: Bassnectar
- [[artist-machinery-study-klaypex-and-complextro-2026]] :see-also — Artist Machinery Study: Klaypex and Complextro
- [[artist-machinery-study-celldweller-2026]] :see-also — Artist Machinery Study: Celldweller

- [[artist-machinery-study-nine-inch-nails-2026]] :see-also — Artist Machinery Study: Nine Inch Nails
