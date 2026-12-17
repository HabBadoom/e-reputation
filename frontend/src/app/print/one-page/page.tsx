"use client";

// Printable one-page report (the server prints it to a 1080 × 1920 PDF, Reports): the report's
// frozen data, no buttons, no AynPulse chrome. `server=1`: the server waits for
// `data-report-ready`; otherwise the print dialog opens once the page fits.
import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useRef, useState } from "react";
import { OnePage, type OnePageData } from "@/components/reports/OnePage";
import { api } from "@/lib/api";

export default function PrintOnePage() {
  return <Suspense fallback={null}><Print /></Suspense>;
}

function Print() {
  const sp = useSearchParams();
  const id = sp.get("report") ?? "";
  const server = sp.get("server") === "1";
  const q = useQuery({ queryKey: ["one-page", id], queryFn: () => api.get<OnePageData>(`/reports/${id}/one-page`), enabled: !!id });
  const [ready, setReady] = useState(false);
  const printed = useRef(false);
  const onReady = useCallback(() => {
    setReady(true);
    if (!server && !printed.current) { printed.current = true; window.print(); }
  }, [server]);
  return (
    <div data-report-ready={ready ? "1" : "0"}>
      {q.data && <OnePage data={q.data} print onReady={onReady} />}
    </div>
  );
}
