"use client";

import { SocialQueue } from "@/components/admin/social-queue";
import { PageHead } from "@/components/admin/page-head";

export default function Page() {
  return (
    <div className="space-y-6">
      <PageHead title="adm.tab.social" />
      <SocialQueue />
    </div>
  );
}
