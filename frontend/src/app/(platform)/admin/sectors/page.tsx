"use client";

import { SectorCatalogEditor } from "@/components/admin/sectors";
import { PageHead } from "@/components/admin/page-head";

export default function Page() {
  return (
    <div className="space-y-6">
      <PageHead title="adm.tab.sectors" />
      <SectorCatalogEditor />
    </div>
  );
}
