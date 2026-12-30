---
tags:
  - production
aliases:
  - Phonk Mastering Guide
  - Rap Hip-Hop Memphis Phonk Mixing Guide
cssclasses:
  - production-guide
date: 2026-12-30
type: synthesis
---

> [!info] Purpose
> Genre loudness and finishing rules for rap, hip-hop, and Memphis phonk,
> written 2026-12-30 after the Cluster Up V1.6 finish came back quieter and
> tamer than its original. Numbers are from published mastering references
> (cited at the end) checked against the owner's own keeper files, measured
> with the house analyzer. This guide governs the Studio mastering service's
> `phonk` target (T-AUD-20) and the workspace finishing chain's phonk preset.

---

## The loudness rule (the one that was wrong)

**House target for phonk and rap masters: -10 LUFS integrated, true peak ceiling -1.0 dBTP.**

- Commercial hip-hop masters commonly land around **-9 LUFS integrated** (surveyed range roughly -10.5 to -8; trap/drill push to -8 or -7). Memphis phonk references sit at **-9 to -7 LUFS**; drift phonk goes louder, -6 to -4.
- The house target sits at the quiet end of that band on the owner's ear, not the references' center: the -9 finish of Cluster Up V1.6 read slightly loud in the stacked sections (hooks, where the limiter works hardest), and the -10 finish was judged better overall (owner's verdict, 2026-12-30). Published numbers aim the first try; his ear sets the house value.
- The old house default, -14 LUFS, is a *streaming delivery* number. Spotify and YouTube normalize playback to about -14 LUFS, Apple Music to about -16 — so a -14 master and a -9 master play at the same volume *on those platforms*.
- **The owner does not listen on those platforms. He plays local files on his phone, and no normalization turns a quiet file back up.** A -14 LUFS local file is simply a quiet file. That is why every mastered file sounded too quiet next to the originals, and why the originals kept winning.
- Measured proof from his own library: the Suno Cluster Up V1.6 original runs peak 0.0 dBFS, RMS -14.4 dBFS. The -14 LUFS finish of the same track came back peak -3.7, RMS -16.7 — quieter on every measure.

Rule going forward: finish to the genre's loudness, not the platform's. -10 LUFS for phonk/rap unless the owner asks otherwise. In the Studio this is the `phonk` entry in `TARGET_LUFS` (`packages/backend/app/services/mastering.py`); the pre-existing platform-named targets (spotify -14, apple -16, competitive -11, amazon -2) are unchanged and remain the right choice for actual platform delivery.

## Low end — the sub is the record

- **Never tame the sub by default in phonk.** No low-shelf cut. The only low-end move in the standard chain is the 35 Hz high-pass, which removes subsonic rumble that wastes headroom; it does not touch the 808's body (fundamental sits 40–70 Hz).
- Keep everything under ~120 Hz effectively mono. Phonk references put the 808 fundamental mono and side energy in the sub at least 12 dB below the mid. The owner's captures are already near-mono down low (stereo correlation 0.95 on V1.6) — check, don't fix.
- **Verification number:** after a finish, compare the sub band's share of total energy (analyzer band `sub_20_120`) *together with overall RMS*. Shares are relative: when a finish raises overall loudness, the limiter holds the biggest peaks — which are the sub's — so the sub's share falls even when its absolute level rose. First field check (Cluster Up V1.6, phonk preset, 2026-12-30): share went 74.6% → 59.6% while overall RMS rose 2.6 dB, which works out to the sub's absolute energy rising roughly +1.6 dB. A share drop alongside an RMS rise is the limiter doing its job; a share drop alongside an RMS *fall* (the -14 finish: 74.6% → 61.0% and RMS -14.4 → -16.7) is the low end actually being taken away. Judge the pair of numbers together, never the share alone.
- If a vocal is buried under 808 harmonics, the reference fix is a small dip around **250 Hz** (-1.5 to -2 dB) to separate the vocal loop from the upper bass — not a sub cut.

## Vocals — presence, in small moves

- The vocal lift is a **broad peaking boost of +2 dB at 3.2 kHz**. Published ranges: phonk references boost 1–3 kHz by +1.5 to +3 dB so chopped vocals stay intelligible on small speakers; hip-hop mastering references put the presence move at 3–5 kHz, in broad 1–3 dB steps. The Studio's Phonk finishing preset carries this as `presence_db: 2` with `sub_cut_db: 0`.
- **Verification number:** the presence band's energy share (`presence_2k_8k`) should rise modestly. On V1.6 the -14 finish pushed it from 4.3% to 10.0% — more than doubled — which is why that copy sounded thin and different instead of just clearer. Judge the finished presence by ear against the original; a *thin* sound (sub share down, RMS flat or down, presence way up) is the failure shape.
- More than +3 dB of presence means the problem is the balance, not the finish. Say so instead of pushing the knob.

## Dynamics and the limiter

- The limiter does the **last 2–4 dB** of the loudness work. If reaching the target needs much more gain than that, the source is quiet — flag it rather than crushing it.
- Loudness range for the genre: roughly **4–9 LU**. Under 4 LU the verses and hooks stop feeling like different sections.
- True peak ceiling **-1.0 dBTP** on loud masters: phone DACs and MP3/AAC encoding both overshoot, and a 0.0-peak file (like the Suno originals) can crackle after encoding even when it meters clean.

## After every finish, check

1. Tempo and key identical to the original — the chain must never move the song.
2. Sub band share read together with overall RMS: share down + RMS up = limiter rebalancing, acceptable; share down + RMS down = the low end was taken, reject the finish.
3. Final LUFS within ~0.5 of target; peak at or under the -1.0 dBTP ceiling.
4. Report the numbers next to the original's — the owner judges from the table, not from adjectives.

## Sources

- SoundsLanka, "AI Mastering for Hip-Hop" (Nov 2026): commercial hip-hop ≈ -9 LUFS integrated, -1 dBTP ceiling, sub mono under ~120 Hz, limiter does the last 2–4 dB. https://www.soundslankamusic.com/2026/11/ai-mastering-hiphop-guide.html
- MasterLUFS genre matrix: hip-hop/trap -10.5 to -8.0 LUFS, true peak -1.0 to -1.5 dBTP. https://masterlufs.com/guides/audio-mastering-levels
- ClearedToDrop, hip-hop & R&B mastering targets: -10 to -7 LUFS, loudness range 4–9 LU, side energy under 150 Hz ≥12 dB below mid. https://clearedtodrop.com/guides/mastering/hip-hop-and-rnb
- Bounce Sessions, hip-hop mastering (Dec 2026): iZotope's 2024 top-10 survey averaged -8.3 LUFS; Spotify normalizes to -14 and advises true peak under -2 dB for louder masters. https://bouncesessions.com/learn/hip-hop-mastering/
- Armon.ai, phonk mixing reference: Memphis phonk -9/-7 LUFS (drift -6/-4), true peak -1/-0.3 dBTP, 808 at -4/-6 LU dominant and mono below 150 Hz, presence 1–3 kHz for vocal intelligibility, crest factor 4–6 dB. https://armonai.app/en/mixing/phonk-memphis-and-drift-phonk
- MusicProductionWiki, Phonk Producer's Bible: mixdown prioritizes low-mid and sub over top end; presence boost 1–3 kHz +1.5 to +3 dB. https://musicproductionwiki.com/bible/phonk
- Quantara, how to master hip-hop: high-pass 20–30 Hz, presence lift 3–5 kHz in 1–3 dB moves, mono check for the 808. https://www.quantaramusic.com/learn/how-to-master-hip-hop

## Related

- [[ai-music-mastering-stems-2026]]:see-also
