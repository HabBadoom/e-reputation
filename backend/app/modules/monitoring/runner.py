"""Executes a monitoring run (job kind "monitoring.run") through the collection pipeline."""

import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.collection.pipeline import collect_for_project
from app.db.models import Brand, MonitoringProject, MonitoringRun
from app.jobs.handlers import PermanentJobError
from app.jobs.queue import Job

log = logging.getLogger("repintel.monitoring")


def execute_run(db: Session, job: Job) -> None:
    try:
        project_id = uuid.UUID(job.payload["project_id"])
    except (KeyError, ValueError) as e:
        raise PermanentJobError("monitoring.run payload needs a valid project_id") from e
    project = db.get(MonitoringProject, project_id)
    if project is None or project.tenant_id != job.tenant_id:
        log.info("monitoring_run_project_gone", extra={"project_id": str(project_id)})
        return  # deleted meanwhile: nothing to do, job succeeds

    run = None
    if run_id := job.payload.get("run_id"):
        run = db.get(MonitoringRun, uuid.UUID(run_id))
    if run is None:
        run = MonitoringRun(tenant_id=project.tenant_id, project_id=project.id,
                            trigger=job.payload.get("trigger", "schedule"))
        db.add(run)
    run.status, run.started_at = "running", datetime.now(UTC)
    db.flush()

    from app.modules.billing.entitlements import plan_info
    brand = db.get(Brand, project.brand_id)
    if not plan_info(db, project.tenant_id).active:
        run.status, run.summary = "skipped", {"reason": "subscription_inactive"}
    elif brand is None or brand.status != "active":
        run.status, run.summary = "skipped", {"reason": "brand_not_active"}
    else:
        from app.social.auto import on_run
        try:
            with db.begin_nested():   # a crash rolls back partial writes, keeps the run row
                run.status, run.summary = collect_for_project(db, project, run)
        except Exception as e:  # noqa: BLE001 — record the failure on the run, don't retry
            log.exception("monitoring_run_failed", extra={"run_id": str(run.id)})
            run.status = "failed"
            run.error = f"{type(e).__name__}: internal error during collection"
            run.summary = {"reason": "internal_error"}
        # After the web collection: automatic social searches, weekly Facebook discovery.
        # Never raises; its outcome is added to the run summary.
        run.summary = {**(run.summary or {}), **on_run(db, project)}
    run.finished_at = datetime.now(UTC)
    project.last_run_at = run.finished_at
    if run.status == "completed":
        _enqueue_analysis(db, project, run)


def _enqueue_analysis(db: Session, project: MonitoringProject, run: MonitoringRun) -> None:
    """Language analysis of this run's new mentions, in batches (separate jobs, retried)."""
    from sqlalchemy import select

    from app.core.config import get_settings
    from app.db.models import Mention
    from app.jobs.queue import enqueue

    ids = [str(i) for i in db.scalars(select(Mention.id).where(
        Mention.tenant_id == project.tenant_id, Mention.first_run_id == run.id))]
    import uuid

    from app.collection.relevance import assess_new
    assess_new(db, project.tenant_id, [uuid.UUID(i) for i in ids])
    size = get_settings().nlp_batch_size
    for i in range(0, len(ids), size):
        enqueue(db, "nlp.analyze", {"mention_ids": ids[i:i + size]},
                tenant_id=project.tenant_id, max_attempts=3)


class RunInProgress(Exception):
    pass


def queue_manual_run(db: Session, tenant_id: uuid.UUID, project: MonitoringProject
                     ) -> MonitoringRun:
    """Queue a run now (API "run now" and the Monitoring agent). Raises RunInProgress."""
    from sqlalchemy import func, select

    from app.jobs.queue import enqueue
    busy = db.scalar(select(func.count()).select_from(MonitoringRun)
                     .where(MonitoringRun.project_id == project.id,
                            MonitoringRun.status.in_(["queued", "running"])))
    if busy:
        raise RunInProgress(str(project.id))
    run = MonitoringRun(tenant_id=tenant_id, project_id=project.id, trigger="manual")
    db.add(run)
    db.flush()
    enqueue(db, "monitoring.run",
            {"project_id": str(project.id), "run_id": str(run.id), "trigger": "manual"},
            tenant_id=tenant_id, max_attempts=3)
    return run
