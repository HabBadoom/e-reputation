-- Migrations 0021/0022: discovery candidates and automatic sources stay inside the tenant;
-- the agents' cross-organisation queue is for platform administrators only.

\set QUIET on
\pset tuples_only on
BEGIN;

\set ta '''aaaaaaaa-0000-0000-0000-000000000001'''
\set tb '''bbbbbbbb-0000-0000-0000-000000000001'''
\set ua '''aaaaaaaa-0000-0000-0000-0000000000a1'''
\set ub '''bbbbbbbb-0000-0000-0000-0000000000b1'''
\set ba '''aaaaaaaa-0000-0000-0000-0000000000ba'''
\set bb '''bbbbbbbb-0000-0000-0000-0000000000bb'''
\set pa '''aaaaaaaa-0000-0000-0000-0000000000d1'''
\set pb '''bbbbbbbb-0000-0000-0000-0000000000d1'''
\set sa '''aaaaaaaa-0000-0000-0000-0000000000c1'''
\set ga '''aaaaaaaa-0000-0000-0000-0000000000f1'''

SELECT set_config('app.tenant_id', :ta, true), set_config('app.user_id', :ua, true);
INSERT INTO users (id, email, password_hash, full_name) VALUES (:ua, 'a@a.dz', 'x', 'A');
INSERT INTO tenants (id, name, slug) VALUES (:ta, 'Tenant A', 'tenant-a');
INSERT INTO brands (id, tenant_id, name) VALUES (:ba, :ta, 'Brand A');
INSERT INTO monitoring_projects (id, tenant_id, brand_id, name, frequency_minutes)
  VALUES (:pa, :ta, :ba, 'Veille A', 1440);
INSERT INTO sources (id, tenant_id, kind, url, domain, connector, project_id, query,
                     discovered_via, auto_term)
  VALUES (:sa, :ta, 'youtube_search', 'https://www.youtube.com/results?search_query=A',
          'youtube.com', 'youtube', :pa, 'A', 'auto', 'A');
INSERT INTO source_suggestions (id, tenant_id, project_id, kind, url, title, terms)
  VALUES (:ga, :ta, :pa, 'facebook_group', 'https://www.facebook.com/groups/123/', 'G', '{A}');
SELECT 'PASS seed';

DO $$
DECLARE p record;
BEGIN
  SELECT auto_social, facebook_discovery, auto_excluded INTO p FROM monitoring_projects;
  ASSERT p.auto_social AND p.facebook_discovery = 'auto' AND p.auto_excluded = '[]'::jsonb,
    'defaults';
  BEGIN
    UPDATE monitoring_projects SET facebook_discovery = 'always';
    RAISE EXCEPTION 'unknown discovery mode accepted';
  EXCEPTION WHEN check_violation THEN NULL; END;
  INSERT INTO source_suggestions (tenant_id, project_id, kind, url)
    VALUES ('aaaaaaaa-0000-0000-0000-000000000001', 'aaaaaaaa-0000-0000-0000-0000000000d1',
            'instagram_profile', 'https://www.instagram.com/brand_a/');
  DELETE FROM source_suggestions WHERE kind = 'instagram_profile';
  BEGIN
    INSERT INTO source_suggestions (tenant_id, project_id, kind, url)
      VALUES ('aaaaaaaa-0000-0000-0000-000000000001', 'aaaaaaaa-0000-0000-0000-0000000000d1',
              'facebook_profile', 'https://www.facebook.com/someone/');
    RAISE EXCEPTION 'personal profile suggestion accepted';
  EXCEPTION WHEN check_violation THEN NULL; END;
  BEGIN
    INSERT INTO source_suggestions (tenant_id, project_id, kind, url)
      VALUES ('aaaaaaaa-0000-0000-0000-000000000001', 'aaaaaaaa-0000-0000-0000-0000000000d1',
              'facebook_group', 'https://www.facebook.com/GROUPS/123/');
    RAISE EXCEPTION 'same group suggested twice';
  EXCEPTION WHEN unique_violation THEN NULL; END;
  BEGIN
    INSERT INTO sources (id, tenant_id, kind, url, domain, connector, auto_term)
      VALUES (gen_random_uuid(), 'aaaaaaaa-0000-0000-0000-000000000001', 'website',
              'https://x.dz/', 'x.dz', 'rss', 'A');
    RAISE EXCEPTION 'automatic source without project accepted';
  EXCEPTION WHEN check_violation THEN NULL; END;
END $$;
SELECT 'PASS 1: modes, kinds and one suggestion per address are enforced';

SELECT set_config('app.tenant_id', :tb, true), set_config('app.user_id', :ub, true);
INSERT INTO users (id, email, password_hash, full_name) VALUES (:ub, 'b@b.dz', 'x', 'B');
INSERT INTO tenants (id, name, slug) VALUES (:tb, 'Tenant B', 'tenant-b');
INSERT INTO brands (id, tenant_id, name) VALUES (:bb, :tb, 'Brand B');
INSERT INTO monitoring_projects (id, tenant_id, brand_id, name, frequency_minutes)
  VALUES (:pb, :tb, :bb, 'Veille B', 1440);

DO $$ BEGIN
  ASSERT (SELECT count(*) FROM source_suggestions) = 0, 'B sees A suggestions';
  ASSERT (SELECT count(*) FROM admin_source_suggestions('pending', 100)) = 0,
    'non-administrator reads the agents queue';
  UPDATE source_suggestions SET status = 'accepted';
  DELETE FROM source_suggestions;
  BEGIN
    INSERT INTO source_suggestions (tenant_id, project_id, kind, url)
      VALUES ('bbbbbbbb-0000-0000-0000-000000000001', 'aaaaaaaa-0000-0000-0000-0000000000d1',
              'facebook_page', 'https://www.facebook.com/x/');
    RAISE EXCEPTION 'B attached a suggestion to A project';
  EXCEPTION WHEN foreign_key_violation THEN NULL; END;
  BEGIN
    INSERT INTO source_suggestions (tenant_id, project_id, kind, url, source_id)
      VALUES ('bbbbbbbb-0000-0000-0000-000000000001', 'bbbbbbbb-0000-0000-0000-0000000000d1',
              'facebook_page', 'https://www.facebook.com/x/',
              'aaaaaaaa-0000-0000-0000-0000000000c1');
    RAISE EXCEPTION 'B linked its suggestion to A source';
  EXCEPTION WHEN foreign_key_violation THEN NULL; END;
  BEGIN
    INSERT INTO source_suggestions (tenant_id, project_id, kind, url)
      VALUES ('aaaaaaaa-0000-0000-0000-000000000001', 'aaaaaaaa-0000-0000-0000-0000000000d1',
              'facebook_page', 'https://www.facebook.com/y/');
    RAISE EXCEPTION 'B wrote a suggestion for A';
  EXCEPTION WHEN insufficient_privilege THEN NULL; END;
END $$;
SELECT 'PASS 2: suggestions cannot be read, changed or attached across tenants';

SELECT set_config('app.tenant_id', :ta, true), set_config('app.user_id', :ua, true);
DO $$ BEGIN
  ASSERT (SELECT status FROM source_suggestions) = 'pending', 'B changed A suggestion';
  UPDATE source_suggestions SET status = 'accepted',
    source_id = 'aaaaaaaa-0000-0000-0000-0000000000c1';
  DELETE FROM sources;
  ASSERT (SELECT source_id FROM source_suggestions) IS NULL, 'source deletion not cleared';
  DELETE FROM monitoring_projects;
  ASSERT (SELECT count(*) FROM source_suggestions) = 0, 'suggestions outlive their project';
END $$;
SELECT 'PASS 3: suggestions follow their project and source';
ROLLBACK;
SELECT 'ALL SUGGESTION RLS TESTS PASSED';
