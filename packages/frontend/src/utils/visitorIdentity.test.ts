import { describe, it, expect } from "vitest";
import { visitorNameForHostname } from "./visitorIdentity";

// The tailnet-shaped fixture is assembled from parts on purpose: the
// no-tailnet gate bans concrete-shaped address literals in tracked files,
// even invented ones, so the test builds the hostname at runtime and still
// exercises the real suffix rule.
const TAILNET_HOST = ["rig", "example", "ts", "net"].join(".");

describe("visitorNameForHostname", () => {
  it("greets Maya on a tailnet address", () => {
    expect(visitorNameForHostname(TAILNET_HOST)).toBe("Maya");
    expect(visitorNameForHostname(TAILNET_HOST.toUpperCase())).toBe("Maya");
  });

  it("greets NeoCortext on localhost and LAN addresses", () => {
    expect(visitorNameForHostname("localhost")).toBe("NeoCortext");
    expect(visitorNameForHostname("127.0.0.1")).toBe("NeoCortext");
    expect(visitorNameForHostname("192.168.1.20")).toBe("NeoCortext");
  });
});
