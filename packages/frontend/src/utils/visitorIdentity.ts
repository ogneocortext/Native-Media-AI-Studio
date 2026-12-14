/**
 * Who the Studio is greeting, decided by the address the page was opened
 * through (owner's ruling, 2026-12-14): the owner works at the rig and
 * opens the Studio on localhost; Maya only ever reaches it over the
 * tailnet address. A ts.net hostname therefore greets Maya; anything
 * else greets the owner by his public name, NeoCortext.
 */
export function visitorNameForHostname(hostname: string): "Maya" | "NeoCortext" {
  return hostname.toLowerCase().endsWith(".ts.net") ? "Maya" : "NeoCortext";
}
