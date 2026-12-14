import { describe, it, expect } from "vitest";
import { visitorNameForHostname } from "./visitorIdentity";

describe("visitorNameForHostname", () => {
  it("greets Maya on a tailnet address", () => {
    expect(visitorNameForHostname("rig.example.ts.net")).toBe("Maya");
    expect(visitorNameForHostname("RIG.EXAMPLE.TS.NET")).toBe("Maya");
  });

  it("greets NeoCortext on localhost and LAN addresses", () => {
    expect(visitorNameForHostname("localhost")).toBe("NeoCortext");
    expect(visitorNameForHostname("127.0.0.1")).toBe("NeoCortext");
    expect(visitorNameForHostname("192.168.1.20")).toBe("NeoCortext");
  });
});
