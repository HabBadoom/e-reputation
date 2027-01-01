"use client";

import { PendingRequests, StatTiles } from "@/components/admin/organizations";
import { PageHead } from "@/components/admin/page-head";

export default function Page() {
  return (
    <div className="space-y-6">
      <PageHead title="nav.a.overview" help="adm.overviewHelp" />
      <StatTiles />
      <PendingRequests />
    </div>
  );
}
