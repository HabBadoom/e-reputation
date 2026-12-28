import { describe, expect, it } from "vitest";
import { translate } from "./i18n";

describe("translate", () => {
  it("chooses the singular or the plural", () => {
    expect(translate("fr", "an.anomalies", { n: 1 })).toBe("1 anomalie détectée");
    expect(translate("fr", "an.anomalies", { n: 0 })).toBe("0 anomalie détectée");
    expect(translate("fr", "an.anomalies", { n: 3 })).toBe("3 anomalies détectées");
    expect(translate("en", "an.anomalies", { n: 1 })).toBe("1 anomaly detected");
    expect(translate("en", "an.anomalies", { n: 0 })).toBe("0 anomalies detected");
    expect(translate("ar", "an.anomalies", { n: 1 })).not.toContain("|");
  });
  it("writes numbers the way the language does", () => {
    expect(translate("fr", "an.insights.mentions", { n: 56.6 })).toBe("56,6 mentions");
    expect(translate("en", "an.insights.mentions", { n: 1500 })).toBe("1,500 mentions");
  });
  it("keeps text values as they are", () => {
    expect(translate("fr", "an.insights.mentions", { n: "12" })).toBe("12 mentions");
  });
});
