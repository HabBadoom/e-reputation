"""Reference list of sectors, managed by the platform operator (docs/catalog.md).

Revision ID: 0032_sector_catalog
Revises: 0031_sectors
Create Date: 2026-12-13

Brands no longer type their sectors: they pick them from this list, so names stay the same
for every organization (no "Huile" / "huiles" / "Huile alimentaire" duplicates).

- `sector_groups`, `sector_catalog`: platform data (no tenant), names in French, English and
  Arabic, `active` to retire an entry without breaking the brands that use it. Seeded from
  migrations/sector_taxonomy.py.
- `sectors.catalog_id`: which entry a brand's sector is. Existing sectors are matched on
  their French name; the others are kept as they are (shown as "to replace").
"""

import importlib.util
import os
import uuid
from pathlib import Path

from alembic import op

revision = "0032_sector_catalog"
down_revision = "0031_sectors"
branch_labels = None
depends_on = None

APP_ROLE = os.environ.get("REPINTEL_DB_APP_ROLE", "repintel_app")


def _taxonomy():  # noqa: ANN202
    spec = importlib.util.spec_from_file_location(
        "sector_taxonomy", Path(__file__).parent.parent / "sector_taxonomy.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _id(kind: str, key: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"repintel:{kind}:{key}")


def _q(v: str) -> str:
    return "'" + v.replace("'", "''") + "'"


def upgrade() -> None:
    x = op.execute
    x(f"""
    CREATE TABLE sector_groups (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      key varchar(60) NOT NULL UNIQUE,
      name_fr varchar(150) NOT NULL CHECK (length(trim(name_fr)) > 0),
      name_en varchar(150) NOT NULL DEFAULT '',
      name_ar varchar(150) NOT NULL DEFAULT '',
      sort_order integer NOT NULL DEFAULT 0,
      active boolean NOT NULL DEFAULT true
    );
    CREATE TABLE sector_catalog (
      id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
      group_id uuid NOT NULL REFERENCES sector_groups (id),
      key varchar(60) NOT NULL UNIQUE,
      name_fr varchar(150) NOT NULL CHECK (length(trim(name_fr)) > 0),
      name_en varchar(150) NOT NULL DEFAULT '',
      name_ar varchar(150) NOT NULL DEFAULT '',
      sort_order integer NOT NULL DEFAULT 0,
      active boolean NOT NULL DEFAULT true
    );
    CREATE UNIQUE INDEX sector_catalog_name_uq ON sector_catalog (group_id, lower(name_fr));
    GRANT SELECT, INSERT, UPDATE ON sector_groups, sector_catalog TO {APP_ROLE};

    ALTER TABLE sectors ADD COLUMN catalog_id uuid REFERENCES sector_catalog (id);
    CREATE UNIQUE INDEX sectors_brand_catalog_uq ON sectors (brand_id, catalog_id);
    """)
    t = _taxonomy()
    for i, (gkey, fr, en, ar) in enumerate(t.GROUPS):
        gid = _id("sector_group", gkey)
        x(f"INSERT INTO sector_groups (id, key, name_fr, name_en, name_ar, sort_order) VALUES "
          f"('{gid}', {_q(gkey)}, {_q(fr)}, {_q(en)}, {_q(ar)}, {(i + 1) * 10})")
        values = ", ".join(
            f"('{_id('sector', key)}', '{gid}', {_q(key)}, {_q(f)}, {_q(e)}, {_q(a)}, {(j + 1) * 10})"
            for j, (key, f, e, a) in enumerate(t.SECTORS[gkey]))
        x("INSERT INTO sector_catalog (id, group_id, key, name_fr, name_en, name_ar, sort_order) "
          f"VALUES {values}")
    # Sectors typed before this list: matched on their French name when possible.
    x("""
    UPDATE sectors s SET catalog_id = c.id, name = c.name_fr
      FROM sector_catalog c WHERE lower(trim(s.name)) = lower(c.name_fr)
    """)


def downgrade() -> None:
    op.execute("""
    DROP INDEX IF EXISTS sectors_brand_catalog_uq;
    ALTER TABLE sectors DROP COLUMN IF EXISTS catalog_id;
    DROP TABLE IF EXISTS sector_catalog;
    DROP TABLE IF EXISTS sector_groups;
    """)
