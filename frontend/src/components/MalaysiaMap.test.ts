import { describe, expect, it } from "vitest";
import { classifyConcentration } from "./MalaysiaMap";

describe("Malaysia map concentration bands", () => {
  it("uses the configured PM2.5 advisory, unhealthy, and severe cutoffs", () => {
    expect(classifyConcentration(14.9, "pm25")).toBe("lower");
    expect(classifyConcentration(15, "pm25")).toBe("elevated");
    expect(classifyConcentration(35, "pm25")).toBe("high");
    expect(classifyConcentration(55, "pm25")).toBe("severe");
  });

  it("uses pollutant-specific PM10 cutoffs and preserves missingness", () => {
    expect(classifyConcentration(44.9, "pm10")).toBe("lower");
    expect(classifyConcentration(45, "pm10")).toBe("elevated");
    expect(classifyConcentration(150, "pm10")).toBe("high");
    expect(classifyConcentration(250, "pm10")).toBe("severe");
    expect(classifyConcentration(null, "pm10")).toBe("no-reading");
  });

  it("honours API-provided threshold bands over the built-in fallback", () => {
    const bands = { pm25: { advisory: 10, unhealthy: 25, severe: 50 } };
    expect(classifyConcentration(11, "pm25", bands)).toBe("elevated");
    expect(classifyConcentration(14, "pm25")).toBe("lower");
    expect(classifyConcentration(26, "pm25", bands)).toBe("high");
    expect(classifyConcentration(51, "pm25", bands)).toBe("severe");
  });
});
