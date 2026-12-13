import type { DraftStatus } from "@/lib/api";

export const STATUS_TONE: Record<DraftStatus, "neutral" | "brand" | "warn" | "neg"> = {
  generating: "neutral", ready: "brand", failed: "neg", submitted: "warn", approved: "brand", rejected: "neg",
};
