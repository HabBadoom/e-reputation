"use client";

import { OrganizationsTable } from "@/components/admin/organizations";
import { useI18n } from "@/components/providers";
import { PageHead } from "@/components/admin/page-head";

export default function Page() {
  const { t } = useI18n();
  return (
    <div className="space-y-6">
      <PageHead title="nav.a.organizations" help="adm.subtitle" />
      <OrganizationsTable title={t("adm.orgs")} />
    </div>
  );
}
