"""Sectors of a brand, and the catalog limits that go with them (docs/catalog.md).

Revision ID: 0031_sectors
Revises: 0030_relevance_recheck2
Create Date: 2026-12-13

- `sectors`: a brand's lines of business (Huile, Margarine, Sucre…). They organise the
  catalog and the comparisons; they are not limited.
- `products.sector_id`, `competitors.sector_id` (NULL: a competitor of the whole brand).
- Entitlements: `max_tracked_names` (brands + products of the organization, what each plan
  sells) and `max_competitors_per_sector` (per brand and sector; competitors without a sector
  count as one group). Starting values below; the operator sets them in the console.
"""

import os
import uuid

from alembic import op

revision = "0031_sectors"
down_revision = "0030_relevance_recheck2"
branch_labels = None
depends_on = None

APP_ROLE = os.environ.get("REPINTEL_DB_APP_ROLE", "repintel_app")
LIMITS = {  # plan: (max_tracked_names, max_competitors_per_sector); None = unlimited
    "trial": (3, 3), "starter": (3, 3), "professional": (10, 5), "business": (30, 8),
    "agency": (60, 10), "enterprise": (None, None), "unlimited": (None, None),
}


def _id(kind: str, key: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"repintel:{kind}:{key}")


def upgrade() -> None:
    x = op.execute
    x(f"""
    CREATE TABLE sectors (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      tenant_id uuid NOT NULL,
      brand_id uuid NOT NULL,
      name varchar(100) NOT NULL CHECK (length(trim(name)) > 0),
      created_at timestamptz NOT NULL DEFAULT now(),
      UNIQUE (tenant_id, id),
      FOREIGN KEY (tenant_id, brand_id) REFERENCES brands (tenant_id, id) ON DELETE CASCADE
    );
    CREATE UNIQUE INDEX sectors_brand_name_uq ON sectors (brand_id, lower(name));
    ALTER TABLE sectors ENABLE ROW LEVEL SECURITY;
    ALTER TABLE sectors FORCE ROW LEVEL SECURITY;
    CREATE POLICY tenant_isolation ON sectors
      USING (tenant_id = app_current_tenant()) WITH CHECK (tenant_id = app_current_tenant());
    GRANT SELECT, INSERT, UPDATE, DELETE ON sectors TO {APP_ROLE};

    ALTER TABLE products ADD COLUMN sector_id uuid REFERENCES sectors (id) ON DELETE SET NULL;
    ALTER TABLE competitors ADD COLUMN sector_id uuid REFERENCES sectors (id) ON DELETE SET NULL;
    CREATE INDEX products_sector_idx ON products (sector_id);
    CREATE INDEX competitors_sector_idx ON competitors (sector_id);
    """)
    for plan, (names, per_sector) in LIMITS.items():
        for key, v in (("max_tracked_names", names), ("max_competitors_per_sector", per_sector)):
            x(f"INSERT INTO plan_entitlements SELECT id, '{key}', {'NULL' if v is None else v} "
              f"FROM plans WHERE id = '{_id('plan', plan)}' ON CONFLICT DO NOTHING")


def downgrade() -> None:
    op.execute("""
    DELETE FROM plan_entitlements WHERE key IN ('max_tracked_names', 'max_competitors_per_sector');
    ALTER TABLE competitors DROP COLUMN IF EXISTS sector_id;
    ALTER TABLE products DROP COLUMN IF EXISTS sector_id;
    DROP TABLE IF EXISTS sectors;
    """)
