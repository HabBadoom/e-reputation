"""Internal roles of the AynPulse team, platform-wide audit view, queue supervision.

Revision ID: 0050_platform_roles
Revises: 0049_scanner_parallel
Create Date: 2026-12-28

- `users.platform_role`: super_admin, platform_manager, technical_admin or support. What each
  role may do is defined in `app/modules/admin/roles.py`. `is_platform_admin` stays "member of
  the AynPulse team"; the two columns are kept consistent by a trigger. Everyone flagged today
  becomes super_admin, so nobody loses access.
- The API role still cannot change either column. A super administrator gives the three limited
  roles through `admin_set_staff_role()`; super_admin itself stays an operator decision (SQL).
- `admin_audit_logs()` (super administrators) and `admin_jobs()` (super and technical
  administrators) read across organizations; each function checks the role itself.
"""

import os

from alembic import op

revision = "0050_platform_roles"
down_revision = "0049_scanner_parallel"
branch_labels = None
depends_on = None

APP_ROLE = os.environ.get("REPINTEL_DB_APP_ROLE", "repintel_app")


def upgrade() -> None:
    op.execute(f"""
    ALTER TABLE users ADD COLUMN platform_role varchar(30)
      CHECK (platform_role IN ('super_admin','platform_manager','technical_admin','support'));
    UPDATE users SET platform_role = 'super_admin' WHERE is_platform_admin;
    ALTER TABLE users ADD CONSTRAINT users_platform_role_ck
      CHECK (is_platform_admin = (platform_role IS NOT NULL));

    CREATE OR REPLACE FUNCTION protect_platform_admin() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF (NEW.is_platform_admin IS DISTINCT FROM OLD.is_platform_admin
          OR NEW.platform_role IS DISTINCT FROM OLD.platform_role)
         AND current_user = '{APP_ROLE}' THEN
        RAISE EXCEPTION 'is_platform_admin can only be changed by an operator'
          USING ERRCODE = '42501';
      END IF;
      RETURN NEW;
    END $$;
    CREATE OR REPLACE FUNCTION protect_platform_admin_insert() RETURNS trigger
      LANGUAGE plpgsql AS $$
    BEGIN
      IF (NEW.is_platform_admin OR NEW.platform_role IS NOT NULL)
         AND current_user = '{APP_ROLE}' THEN
        RAISE EXCEPTION 'is_platform_admin can only be set by an operator' USING ERRCODE = '42501';
      END IF;
      RETURN NEW;
    END $$;

    -- Runs after the protection triggers (alphabetical order).
    CREATE FUNCTION sync_platform_role() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF TG_OP = 'UPDATE' THEN
        IF NEW.platform_role IS DISTINCT FROM OLD.platform_role
           AND NEW.is_platform_admin = OLD.is_platform_admin THEN
          NEW.is_platform_admin := NEW.platform_role IS NOT NULL;
          RETURN NEW;
        END IF;
      END IF;
      IF NEW.is_platform_admin THEN
        NEW.platform_role := coalesce(NEW.platform_role, 'super_admin');
      ELSE
        NEW.platform_role := NULL;
      END IF;
      RETURN NEW;
    END $$;
    CREATE TRIGGER users_sync_platform_role BEFORE INSERT OR UPDATE ON users
      FOR EACH ROW EXECUTE FUNCTION sync_platform_role();

    CREATE FUNCTION app_platform_role() RETURNS text
      LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
      SELECT platform_role::text FROM users WHERE id = app_current_user() AND status = 'active'
    $$;

    CREATE FUNCTION admin_staff() RETURNS TABLE (
        user_id uuid, email text, full_name text, platform_role text, mfa_enabled boolean,
        last_login_at timestamptz)
      LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
      BEGIN
        IF app_platform_role() IS DISTINCT FROM 'super_admin' THEN
          RAISE EXCEPTION 'super administrators only' USING ERRCODE = '42501';
        END IF;
        RETURN QUERY
        SELECT u.id, u.email::text, u.full_name::text, u.platform_role::text,
               EXISTS (SELECT 1 FROM user_mfa m WHERE m.user_id = u.id
                         AND m.enabled_at IS NOT NULL),
               u.last_login_at
        FROM users u WHERE u.platform_role IS NOT NULL
        ORDER BY (u.platform_role = 'super_admin') DESC, u.email;
      END $$;

    -- p_role NULL removes the person from the team. Returns the previous role.
    CREATE FUNCTION admin_set_staff_role(p_email text, p_role text) RETURNS TABLE (
        user_id uuid, previous text)
      LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
      DECLARE v users%ROWTYPE;
      BEGIN
        IF app_platform_role() IS DISTINCT FROM 'super_admin' THEN
          RAISE EXCEPTION 'super administrators only' USING ERRCODE = '42501';
        END IF;
        IF p_role IS NOT NULL
           AND p_role NOT IN ('platform_manager','technical_admin','support') THEN
          RAISE EXCEPTION 'this role is given by an operator' USING ERRCODE = '42501';
        END IF;
        SELECT * INTO v FROM users u WHERE lower(u.email) = lower(trim(p_email)) FOR UPDATE;
        IF v.id IS NULL OR v.status <> 'active' OR v.email_verified_at IS NULL THEN
          RAISE EXCEPTION 'no such account' USING ERRCODE = 'P0002';
        END IF;
        IF v.id = app_current_user() OR v.platform_role = 'super_admin' THEN
          RAISE EXCEPTION 'super administrators are managed by an operator'
            USING ERRCODE = '42501';
        END IF;
        UPDATE users u SET platform_role = p_role, is_platform_admin = (p_role IS NOT NULL)
          WHERE u.id = v.id;
        RETURN QUERY SELECT v.id, v.platform_role::text;
      END $$;

    CREATE INDEX audit_logs_time_idx ON audit_logs (created_at DESC);
    CREATE FUNCTION admin_audit_logs(p_tenant uuid, p_action text, p_limit int, p_offset int)
      RETURNS TABLE (id uuid, tenant_id uuid, tenant_name text, action text, actor_email text,
                     target_type text, target_id uuid, metadata jsonb, ip text, request_id text,
                     created_at timestamptz, total bigint)
      LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
      BEGIN
        IF app_platform_role() IS DISTINCT FROM 'super_admin' THEN
          RAISE EXCEPTION 'super administrators only' USING ERRCODE = '42501';
        END IF;
        RETURN QUERY
        SELECT a.id, a.tenant_id, t.name::text, a.action::text, u.email::text,
               a.target_type::text, a.target_id, a.metadata, host(a.ip), a.request_id::text,
               a.created_at, count(*) OVER ()
        FROM audit_logs a JOIN tenants t ON t.id = a.tenant_id
        LEFT JOIN users u ON u.id = a.actor_user_id
        WHERE (p_tenant IS NULL OR a.tenant_id = p_tenant)
          AND (p_action IS NULL OR starts_with(a.action, p_action))
        ORDER BY a.created_at DESC, a.id
        LIMIT least(greatest(p_limit, 1), 200) OFFSET greatest(p_offset, 0);
      END $$;

    -- Counts and failures only: job payloads never leave the queue.
    CREATE FUNCTION admin_jobs() RETURNS jsonb
      LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
      BEGIN
        IF coalesce(app_platform_role(), '') NOT IN ('super_admin','technical_admin') THEN
          RAISE EXCEPTION 'technical administrators only' USING ERRCODE = '42501';
        END IF;
        RETURN jsonb_build_object(
          'due', (SELECT count(*) FROM jobs WHERE status = 'pending' AND run_after <= now()),
          'oldest_due_seconds', (SELECT coalesce(extract(epoch FROM now() - min(run_after)), 0)::int
              FROM jobs WHERE status = 'pending' AND run_after <= now()),
          'kinds', (SELECT coalesce(jsonb_agg(to_jsonb(k) ORDER BY k.kind), '[]') FROM (
              SELECT kind, count(*) FILTER (WHERE status = 'pending') AS pending,
                     count(*) FILTER (WHERE status = 'running') AS running,
                     count(*) FILTER (WHERE status = 'succeeded'
                       AND finished_at > now() - interval '24 hours') AS succeeded_24h,
                     count(*) FILTER (WHERE status = 'dead'
                       AND finished_at > now() - interval '7 days') AS dead_7d,
                     max(finished_at) FILTER (WHERE status = 'succeeded') AS last_success_at
              FROM jobs GROUP BY kind) k),
          'failures', (SELECT coalesce(jsonb_agg(to_jsonb(f) ORDER BY f.finished_at DESC), '[]')
            FROM (SELECT j.id, j.kind, t.name AS tenant_name, j.attempts,
                         left(j.last_error, 300) AS error, j.finished_at
                  FROM jobs j LEFT JOIN tenants t ON t.id = j.tenant_id
                  WHERE j.status = 'dead' AND j.finished_at > now() - interval '7 days'
                  ORDER BY j.finished_at DESC LIMIT 50) f));
      END $$;

    REVOKE ALL ON FUNCTION admin_staff(), admin_set_staff_role(text, text), admin_jobs(),
      admin_audit_logs(uuid, text, int, int), app_platform_role() FROM PUBLIC;
    GRANT EXECUTE ON FUNCTION admin_staff(), admin_set_staff_role(text, text), admin_jobs(),
      admin_audit_logs(uuid, text, int, int), app_platform_role() TO {APP_ROLE};
    """)


def downgrade() -> None:
    # The limited roles do not exist before this revision: those people leave the team rather
    # than become full administrators.
    op.execute(f"""
    DROP FUNCTION IF EXISTS admin_jobs();
    DROP FUNCTION IF EXISTS admin_audit_logs(uuid, text, int, int);
    DROP INDEX IF EXISTS audit_logs_time_idx;
    DROP FUNCTION IF EXISTS admin_set_staff_role(text, text);
    DROP FUNCTION IF EXISTS admin_staff();
    DROP FUNCTION IF EXISTS app_platform_role();
    UPDATE users SET is_platform_admin = false WHERE platform_role <> 'super_admin';
    DROP TRIGGER IF EXISTS users_sync_platform_role ON users;
    DROP FUNCTION IF EXISTS sync_platform_role();
    CREATE OR REPLACE FUNCTION protect_platform_admin() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
      IF NEW.is_platform_admin IS DISTINCT FROM OLD.is_platform_admin
         AND current_user = '{APP_ROLE}' THEN
        RAISE EXCEPTION 'is_platform_admin can only be changed by an operator'
          USING ERRCODE = '42501';
      END IF;
      RETURN NEW;
    END $$;
    CREATE OR REPLACE FUNCTION protect_platform_admin_insert() RETURNS trigger
      LANGUAGE plpgsql AS $$
    BEGIN
      IF NEW.is_platform_admin AND current_user = '{APP_ROLE}' THEN
        RAISE EXCEPTION 'is_platform_admin can only be set by an operator' USING ERRCODE = '42501';
      END IF;
      RETURN NEW;
    END $$;
    ALTER TABLE users DROP CONSTRAINT IF EXISTS users_platform_role_ck;
    ALTER TABLE users DROP COLUMN IF EXISTS platform_role;
    """)
