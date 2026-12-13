/**
 * FirstRunGate — gate for the Dashboard route.
 *
 * Sends a first-time user with an empty library to the onboarding path.
 * A user with a non-empty library is left alone — the banner on the Dashboard
 * offers the path instead of taking it.
 *
 * Two conditions guard the redirect, both load-bearing: it fires only for a
 * genuine first run (the detector flag unset), and only when the library
 * load succeeded. A failed load also leaves the entries empty, and bouncing
 * on that would trap every user on the onboarding page whenever the backend
 * hiccups — empty-because-offline is not empty.
 *
 * Extracted into its own file so App.tsx can import it statically without
 * pulling the heavy OnboardingPage / OnboardingFlow component tree into the
 * main chunk. OnboardingPage remains lazy-loaded via `lazy()` in App.tsx.
 */

import { useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { useAudioLibrary } from "../../hooks/useAudioLibrary";
import { useFirstRunDetector } from "./FirstRunDetector";

export function FirstRunGate({ children }: { children: React.ReactNode }) {
  const navigate = useNavigate();
  const { isFirstRun } = useFirstRunDetector();
  const { entries, isLoading, error } = useAudioLibrary();

  useEffect(() => {
    if (isFirstRun !== true || isLoading || error) return;
    if (entries.length === 0) void navigate("/onboarding", { replace: true });
  }, [isFirstRun, isLoading, error, entries.length, navigate]);

  // While the gate is deciding, render nothing rather than flashing the
  // dashboard at someone who is about to be redirected.
  if (isFirstRun === true && !isLoading && !error && entries.length === 0) return null;

  return <>{children}</>;
}
