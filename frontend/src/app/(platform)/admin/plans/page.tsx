"use client";

import { Plans } from "@/components/admin/plans";
import { PageHead } from "@/components/admin/page-head";

export default function Page() {
  return (
    <div className="space-y-6">
      <PageHead title="nav.a.plans" />
      <Plans />
    </div>
  );
}
