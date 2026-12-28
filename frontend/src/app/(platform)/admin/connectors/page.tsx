"use client";

import { Connectors } from "@/components/admin/connectors";
import { PageHead } from "@/components/admin/page-head";

export default function Page() {
  return (
    <div className="space-y-6">
      <PageHead title="nav.a.connectors" />
      <Connectors />
    </div>
  );
}
