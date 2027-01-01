"use client";

import { Suspense } from "react";
import { ClientMentions } from "@/components/admin/mentions";
import { PageHead } from "@/components/admin/page-head";

export default function Page() {
  return (
    <div className="space-y-6">
      <PageHead title="nav.a.mentions" help="adm.m.help" />
      <Suspense><ClientMentions /></Suspense>
    </div>
  );
}
