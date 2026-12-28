"use client";

import { ScannerAccounts, ScannerReview } from "@/components/admin/scanner";
import { PageHead } from "@/components/admin/page-head";

export default function Page() {
  return (
    <div className="space-y-6">
      <PageHead title="adm.tab.scanner" />
      <ScannerReview />
      <ScannerAccounts />
    </div>
  );
}
