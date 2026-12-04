/**
 * Character Sheet -- the turnaround grid for Maya's reference sheet.
 *
 * The layout follows the five-panel sheet researched 2026-12-03 (face row
 * plus full-body strip). The sheet itself is the backbone of the Maya LoRA
 * dataset and the reference-conditioning source for every image pipeline:
 * it teaches the head and hair as one 3D object instead of eight unrelated
 * portraits. Slots render as labeled placeholders until each view is
 * generated; generation is anchored to anchor v7 and image-fed, never
 * text-only (a text-only sheet drifts -- the 2026-12-03 ComfyUI lean
 * plate is the standing lesson). Spec: workspace
 * lora-training-spec-maya-turnaround-2026-12-03.md, Job 2.
 */

import { Card } from "../../components/common";

interface SheetSlot {
  label: string;
  note: string;
  aspect: string;
}

const FACE_SLOTS: SheetSlot[] = [
  {
    label: "Front face",
    note: "Neutral expression, eyes on the upper-third line. The identity reference every other panel is graded against.",
    aspect: "aspect-[3/4]",
  },
  {
    label: "Three-quarter left",
    note: "Hair falls the same way as the anchor; the violet weave stays in the crown band and front lengths.",
    aspect: "aspect-[3/4]",
  },
  {
    label: "Three-quarter right",
    note: "Mirror check: same fall, same weave placement, no new part line invented by the angle.",
    aspect: "aspect-[3/4]",
  },
  {
    label: "Full side profile",
    note: "Nose line stays small and straight; hair length reads clean past the shoulder.",
    aspect: "aspect-[3/4]",
  },
  {
    label: "Back of head",
    note: "The violet weave must read from behind. This panel is the one text prompts always forget.",
    aspect: "aspect-[3/4]",
  },
];

const BODY_SLOTS: SheetSlot[] = [
  {
    label: "Full-body front",
    note: "Anchor corset, proportions matched to anchor v7. Sash of the hair down the front, pendant at the convergence.",
    aspect: "aspect-[2/3]",
  },
  {
    label: "Full-body side",
    note: "Corset silhouette and hair length to the waist, read from the side with nothing hidden by the pose.",
    aspect: "aspect-[2/3]",
  },
  {
    label: "Full-body back",
    note: "Corset back and the full fall of the hair from behind; the weave pattern continues, it does not restart.",
    aspect: "aspect-[2/3]",
  },
];

function Slot({ slot }: { slot: SheetSlot }) {
  return (
    <div className="space-y-2">
      <div
        className={`${slot.aspect} flex items-center justify-center rounded-lg border border-dashed border-border bg-background/50 px-3 text-center`}
      >
        <span className="text-xs text-muted">Awaiting generation</span>
      </div>
      <div>
        <div className="text-sm font-medium text-foreground">{slot.label}</div>
        <p className="text-xs leading-relaxed text-muted">{slot.note}</p>
      </div>
    </div>
  );
}

export function CharacterSheetPage() {
  return (
    <div className="mx-auto max-w-6xl space-y-6 p-4 pb-10 md:p-6">
      <div>
        <h1 className="text-2xl font-bold text-foreground">Character Sheet</h1>
        <p className="mt-2 max-w-3xl text-sm leading-relaxed text-gray-400">
          Maya's turnaround grid: the multi-angle reference sheet that backs the LoRA dataset and
          gives every image pipeline the same girl to draw. Built anchored to anchor v7, image-fed,
          one angle at a time.
        </p>
      </div>

      <Card className="space-y-4 border border-border/60 p-4">
        <h2 className="font-semibold text-foreground">Face and head</h2>
        <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-5">
          {FACE_SLOTS.map((slot) => (
            <Slot key={slot.label} slot={slot} />
          ))}
        </div>
      </Card>

      <Card className="space-y-4 border border-border/60 p-4">
        <h2 className="font-semibold text-foreground">Full body</h2>
        <div className="grid grid-cols-2 gap-4 md:grid-cols-3">
          {BODY_SLOTS.map((slot) => (
            <Slot key={slot.label} slot={slot} />
          ))}
        </div>
      </Card>

      <div className="grid gap-4 md:grid-cols-2">
        <Card className="space-y-2 border border-border/60 p-4">
          <h2 className="font-semibold text-foreground">How the sheet gets built</h2>
          <ul className="list-disc space-y-1 pl-5 text-sm leading-relaxed text-gray-400">
            <li>Anchored to anchor v7 and image-fed. Never text-only: words alone drift to a stranger.</li>
            <li>Route A: image-edit the anchor into each angle, one panel at a time.</li>
            <li>
              Route B, the 360 trick: seed a video turn from the anchored front view and screenshot
              the angles the model invents consistently.
            </li>
            <li>
              Face-blotting: when the finished sheet feeds a two-character frame, blot every face
              but one so the generator cannot blend them.
            </li>
          </ul>
        </Card>
        <Card className="space-y-2 border border-border/60 p-4">
          <h2 className="font-semibold text-foreground">Sheet conditions</h2>
          <ul className="list-disc space-y-1 pl-5 text-sm leading-relaxed text-gray-400">
            <li>Neutral expression, plain mid-tone ground, flat even light.</li>
            <li>Hair fully down, woven violet in place, no headset in any panel.</li>
            <li>Anchor corset in every panel; no wardrobe drift between angles.</li>
            <li>Acceptance is the owner's eyes, each panel beside anchor v7.</li>
          </ul>
        </Card>
      </div>
    </div>
  );
}
