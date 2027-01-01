import { describe, expect, it } from "vitest";
import { amountDue, clientInvoiceTone, parseMoney, USAGE_ROWS } from "./billing";

describe("client billing", () => {
  it("adds up what is due, by currency", () => {
    expect(amountDue([
      { status: "pending", currency: "DZD", total_minor: 100 }, { status: "overdue", currency: "DZD", total_minor: 50 },
      { status: "paid", currency: "DZD", total_minor: 900 }, { status: "cancelled", currency: "EUR", total_minor: 7 },
      { status: "pending", currency: "EUR", total_minor: 5 },
    ])).toEqual([{ currency: "DZD", minor: 150 }, { currency: "EUR", minor: 5 }]);
    expect(amountDue([])).toEqual([]);
  });
  it("marks an overdue invoice", () => {
    expect(clientInvoiceTone("overdue")).toBe("neg");
    expect(clientInvoiceTone("paid")).toBe("brand");
  });
  it("shows no internal counter", () => {
    expect(USAGE_ROWS.filter((k) => /ai_|mentions|frequency|browser|facebook|youtube|token/.test(k))).toEqual([]);
  });
  it("reads an amount typed by hand", () => {
    expect(parseMoney("15 000,50")).toBe(1500050);
    expect(parseMoney("abc")).toBeNull();
  });
});
