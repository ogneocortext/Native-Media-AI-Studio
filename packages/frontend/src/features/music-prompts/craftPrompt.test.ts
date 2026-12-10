import { describe, it, expect, vi } from "vitest";
import {
  buildCraftRequest,
  craftTempoHint,
  generateCraftPrompt,
  safetyFindings,
  safetyHasProblems,
  type CraftFetchFn,
  type CraftFormState,
} from "./craftPrompt";

const baseForm: CraftFormState = {
  family: "synthwave",
  substyle: "outrun",
  tempo: "99",
  vocal: "female",
  theme: "driving home at dawn",
};

describe("buildCraftRequest", () => {
  it("assembles the full brief for a synthwave song", () => {
    expect(buildCraftRequest(baseForm)).toEqual({
      family: "synthwave",
      substyle: "outrun",
      tempo_bpm: 99,
      vocal: "female",
      theme: "driving home at dawn",
    });
  });

  it("omits the theme when it is blank", () => {
    const req = buildCraftRequest({ ...baseForm, theme: "   " });
    expect(req).not.toHaveProperty("theme");
  });

  it("trims the theme", () => {
    expect(buildCraftRequest({ ...baseForm, theme: "  neon rain  " }).theme).toBe("neon rain");
  });

  it("omits tempo_bpm when the tempo input is empty, so the family band applies", () => {
    const req = buildCraftRequest({ ...baseForm, tempo: "" });
    expect(req).not.toHaveProperty("tempo_bpm");
  });

  it("omits tempo_bpm for a non-numeric or non-positive tempo", () => {
    expect(buildCraftRequest({ ...baseForm, tempo: "fast" })).not.toHaveProperty("tempo_bpm");
    expect(buildCraftRequest({ ...baseForm, tempo: "0" })).not.toHaveProperty("tempo_bpm");
    expect(buildCraftRequest({ ...baseForm, tempo: "-90" })).not.toHaveProperty("tempo_bpm");
  });

  it("drops substyle for families that have none, even if the form holds one", () => {
    const req = buildCraftRequest({ ...baseForm, family: "phonk" });
    expect(req).not.toHaveProperty("substyle");
    expect(req.family).toBe("phonk");
  });

  it("sends vocal 'instrumental' explicitly", () => {
    expect(buildCraftRequest({ ...baseForm, vocal: "instrumental" }).vocal).toBe("instrumental");
  });
});

describe("craftTempoHint", () => {
  it("uses the substyle band for synthwave", () => {
    expect(craftTempoHint({ family: "synthwave", substyle: "darksynth" })).toBe("105-140 BPM");
    expect(craftTempoHint({ family: "synthwave", substyle: "outrun" })).toBe("100-118 BPM");
  });

  it("uses the family band for families without substyles", () => {
    expect(craftTempoHint({ family: "dubstep", substyle: "outrun" })).toBe("138-145 BPM");
  });
});

describe("generateCraftPrompt", () => {
  const okResponse = {
    platform: "suno_v6",
    title: "Neon Mile",
    style: "synthwave, outrun, analog bass",
    exclude: "no static bass",
    lyrics: "[Verse]\n...",
    safety: { ok: true, warnings: [] },
  };

  function fakeFetch(body: unknown, ok = true, statusText = "OK") {
    const fetchFn: CraftFetchFn = vi.fn(
      async () =>
        await Promise.resolve({
          ok,
          status: ok ? 200 : 500,
          statusText,
          json: async () => await Promise.resolve(body),
        }),
    );
    return fetchFn;
  }

  it("posts the assembled brief to the craft endpoint and returns the result", async () => {
    const fetchFn = fakeFetch(okResponse);
    const result = await generateCraftPrompt(buildCraftRequest(baseForm), {
      apiBase: "http://backend",
      fetchFn,
    });
    expect(result).toEqual(okResponse);
    expect(fetchFn).toHaveBeenCalledTimes(1);
    const [url, init] = (fetchFn as ReturnType<typeof vi.fn>).mock.calls[0] as [
      string,
      RequestInit,
    ];
    expect(url).toBe("http://backend/api/music-prompts/craft");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body as string)).toEqual({
      family: "synthwave",
      substyle: "outrun",
      tempo_bpm: 99,
      vocal: "female",
      theme: "driving home at dawn",
    });
  });

  it("throws the backend detail on a non-ok response", async () => {
    const fetchFn = fakeFetch({ detail: "unknown family" }, false, "Bad Request");
    await expect(
      generateCraftPrompt(buildCraftRequest(baseForm), { apiBase: "", fetchFn }),
    ).rejects.toThrow("unknown family");
  });

  it("falls back to a generic message when the error body has no detail", async () => {
    const fetchFn = fakeFetch({}, false, "Internal Server Error");
    await expect(
      generateCraftPrompt(buildCraftRequest(baseForm), { apiBase: "", fetchFn }),
    ).rejects.toThrow("Craft generation failed");
  });
});

describe("safety verdicts", () => {
  const finding = {
    kind: "production_direction",
    line: 3,
    text: "wobble",
    suggestion: "Move production notes to the Style field.",
    message: "Production-direction word 'wobble' in lyric line 3 may get sung.",
  };

  it("treats a missing verdict as no problems", () => {
    expect(safetyFindings(undefined)).toEqual([]);
    expect(safetyHasProblems(undefined)).toBe(false);
    expect(safetyHasProblems(null)).toBe(false);
  });

  it("reads findings from the warnings key and flags them as problems", () => {
    const safety = { ok: false, warnings: [finding] };
    expect(safetyFindings(safety)).toEqual([finding]);
    expect(safetyHasProblems(safety)).toBe(true);
  });

  it("reads findings from the findings or issues keys", () => {
    expect(safetyFindings({ findings: [finding] })).toEqual([finding]);
    expect(safetyFindings({ issues: ["plain string warning"] })).toEqual(["plain string warning"]);
  });

  it("flags a false ok/passed flag even with an empty findings list", () => {
    expect(safetyHasProblems({ ok: false, warnings: [] })).toBe(true);
    expect(safetyHasProblems({ passed: false })).toBe(true);
  });

  it("passes a clean verdict", () => {
    expect(safetyHasProblems({ ok: true, warnings: [] })).toBe(false);
  });
});
