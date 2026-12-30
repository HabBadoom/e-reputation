"""Job handlers. Each runs in its own transaction with the DB context set to the job's
tenant (no user). Raise to fail (and retry); raise PermanentJobError to dead-letter now."""

import logging
from collections.abc import Callable

from sqlalchemy.orm import Session

from app.jobs.queue import Job
from app.modules.notifications.email import EmailDeliveryError, EmailMessage, get_email_provider

log = logging.getLogger("repintel.jobs")


class PermanentJobError(Exception):
    """Retrying cannot help (bad payload, deleted target…)."""


Handler = Callable[[Session, Job], None]
HANDLERS: dict[str, Handler] = {}


def handler(kind: str) -> Callable[[Handler], Handler]:
    def deco(fn: Handler) -> Handler:
        HANDLERS[kind] = fn
        return fn
    return deco


@handler("email.send")
def send_email(db: Session, job: Job) -> None:
    p = job.payload
    try:
        msg = EmailMessage(to_email=p["to_email"], to_name=p.get("to_name", ""),
                           subject=p["subject"], html=p["html"], text=p["text"],
                           tags=tuple(p.get("tags", [])))
    except KeyError as e:
        raise PermanentJobError(f"malformed email payload: missing {e}") from e
    try:
        get_email_provider().send(msg)
    except EmailDeliveryError:
        raise  # transient: retried with backoff
    from app.billing import usage
    usage.record(db, job.tenant_id, "emails_sent", 1)


@handler("monitoring.run")
def monitoring_run(db: Session, job: Job) -> None:
    from app.modules.monitoring.runner import execute_run  # avoid import cycle
    execute_run(db, job)


@handler("nlp.analyze")
def nlp_analyze(db: Session, job: Job) -> None:
    import uuid

    from app.nlp.service import analyze_mentions
    try:
        ids = [uuid.UUID(x) for x in job.payload["mention_ids"]]
    except (KeyError, ValueError, TypeError) as e:
        raise PermanentJobError("nlp.analyze needs mention_ids") from e
    if job.tenant_id is None:
        raise PermanentJobError("nlp.analyze needs a tenant")
    stats = analyze_mentions(db, job.tenant_id, ids)
    if stats.get("stopped") == "rate_limited":
        from app.nlp.budget import retry_soon
        stats["retried_later"] = retry_soon(db, job.tenant_id, ids,
                                            int(job.payload.get("tries") or 0))
    log.info("nlp_analyzed", extra=stats)
    # New labels can change trends, spikes and crises: evaluate soon (once while pending).
    from sqlalchemy import text
    db.execute(text("SELECT request_alert_evaluation()"))


@handler("nlp.benchmark")
def nlp_benchmark(db: Session, job: Job) -> None:
    import uuid

    from app.db.models import LanguageEvaluationRun
    from app.db.session import set_context
    from app.nlp.service import run_benchmark
    try:
        run_id = uuid.UUID(job.payload["run_id"])
        admin = uuid.UUID(job.payload["requested_by"])
    except (KeyError, ValueError) as e:
        raise PermanentJobError("nlp.benchmark needs run_id and requested_by") from e
    set_context(db, tenant_id=None, user_id=admin)   # corpus is readable by platform admins only
    run = db.get(LanguageEvaluationRun, run_id)
    if run is None:
        raise PermanentJobError("evaluation run not found")
    run_benchmark(db, run)


@handler("alerts.evaluate")
def alerts_evaluate(db: Session, job: Job) -> None:
    from app.alerts.engine import evaluate_tenant
    if job.tenant_id is None:
        raise PermanentJobError("alerts.evaluate needs a tenant")
    evaluate_tenant(db, job.tenant_id)


@handler("webhook.deliver")
def webhook_deliver(db: Session, job: Job) -> None:
    import uuid

    from app.alerts.webhooks import WebhookDeliveryError, alert_payload, post
    from app.db.models import Alert, Webhook
    from app.db.session import session_scope, set_context
    try:
        hook_id = uuid.UUID(job.payload["webhook_id"])
        alert_id = uuid.UUID(job.payload["alert_id"])
    except (KeyError, ValueError, TypeError) as e:
        raise PermanentJobError("webhook.deliver needs webhook_id and alert_id") from e
    hook, alert = db.get(Webhook, hook_id), db.get(Alert, alert_id)
    if hook is None or alert is None:
        raise PermanentJobError("webhook or alert no longer exists")
    if not hook.enabled:
        return   # disabled since: drop silently (the alert stays visible in-app)
    try:
        post(hook, alert_payload(alert), alert.id)
    except WebhookDeliveryError:
        # This transaction is rolled back on failure: record the outcome separately so the
        # UI can show why deliveries fail, then raise to retry with backoff.
        status, error, at = hook.last_status, hook.last_error, hook.last_delivery_at
        with session_scope() as s2:
            set_context(s2, tenant_id=job.tenant_id, user_id=None)
            h2 = s2.get(Webhook, hook_id)
            if h2 is not None:
                h2.last_status, h2.last_error, h2.last_delivery_at = status, error, at
        raise


@handler("report.generate")
def report_generate(db: Session, job: Job) -> None:
    import uuid

    from app.db.models import Report
    from app.db.session import session_scope, set_context
    from app.reports.formats import generate
    try:
        report_id = uuid.UUID(job.payload["report_id"])
    except (KeyError, ValueError, TypeError) as e:
        raise PermanentJobError("report.generate needs report_id") from e
    report = db.get(Report, report_id)
    if report is None:
        raise PermanentJobError("report not found")
    try:
        with db.begin_nested():
            generate(db, report)
    except Exception as e:
        log.exception("report_failed", extra={"report_id": str(report_id)})
        with session_scope() as s2:
            set_context(s2, tenant_id=job.tenant_id, user_id=None)
            r2 = s2.get(Report, report_id)
            if r2 is not None:
                r2.status, r2.error = "failed", f"{type(e).__name__}: generation failed"
        raise PermanentJobError("report generation failed") from e


@handler("ai.task")
def ai_task(db: Session, job: Job) -> None:
    import uuid

    from app.agents.orchestrator import run_task
    try:
        task_id = uuid.UUID(job.payload["task_id"])
    except (KeyError, ValueError, TypeError) as e:
        raise PermanentJobError("ai.task needs task_id") from e
    try:
        with db.begin_nested():
            run_task(db, task_id)
    except Exception as e:
        log.exception("ai_task_crashed", extra={"task_id": str(task_id)})
        from app.db.models import AiTask
        task = db.get(AiTask, task_id)
        if task is not None:
            task.status, task.error = "failed", f"internal_error:{type(e).__name__}"
        return


@handler("catalog.assist")
def catalog_assist(db: Session, job: Job) -> None:
    """Brand assistant: search and AI for a catalog draft (docs/brand-assistant.md)."""
    import uuid
    from datetime import UTC, datetime

    from app.brand_assistant.service import generate
    from app.db.models import CatalogDraft
    try:
        d = db.get(CatalogDraft, uuid.UUID(job.payload["draft_id"]))
    except (KeyError, ValueError, TypeError) as e:
        raise PermanentJobError("catalog.assist needs draft_id") from e
    if d is None or d.status != "generating":
        return
    try:
        generate(db, d)
    except Exception:
        d.status, d.error = "failed", "unexpected_error"
        log.exception("brand_assistant_failed")
    d.updated_at = datetime.now(UTC)


@handler("relevance.assess")
def relevance_assess(db: Session, job: Job) -> None:
    """Re-check a brand's mentions (after a catalog change, or once after migration 0028)."""
    import uuid

    from app.collection.relevance import assess
    try:
        brand_id = uuid.UUID(job.payload["brand_id"])
    except (KeyError, ValueError, TypeError) as e:
        raise PermanentJobError("relevance.assess needs brand_id") from e
    if job.tenant_id is None:
        raise PermanentJobError("relevance.assess needs a tenant")
    log.info("relevance_assessed", extra={"counts": assess(db, job.tenant_id, brand_id)})


@handler("platform.daily")
def platform_daily(db: Session, job: Job) -> None:
    from app.billing.maintenance import run_daily
    run_daily()


@handler("scanner.extract")
def scanner_extract(db: Session, job: Job) -> None:
    """Read one Scanner screenshot with the vision model (phase 4), in the agent's context."""
    import uuid

    from app.db.session import set_scanner_context
    from app.scanner.extraction import service
    try:
        account_id = uuid.UUID(job.payload["account_id"])
        item_id = uuid.UUID(job.payload["item_id"])
    except (KeyError, ValueError) as e:
        raise PermanentJobError("malformed scanner.extract payload") from e
    set_scanner_context(db, account_id=account_id)
    service.run(db, item_id, attempt=job.attempts,
                last_attempt=job.attempts >= job.max_attempts)


@handler("scanner.video")
def scanner_video(db: Session, job: Job) -> None:
    """Cut one imported screen recording into screenshots (0.32.0), in the agent's context.
    On the last failed attempt the video shows "failed" to the agent."""
    import uuid

    from app.scanner import videos
    try:
        account_id = uuid.UUID(job.payload["account_id"])
        video_id = uuid.UUID(job.payload["video_id"])
    except (KeyError, ValueError) as e:
        raise PermanentJobError("malformed scanner.video payload") from e
    try:
        videos.run(db, account_id, video_id)
    except Exception:
        if job.attempts >= job.max_attempts:
            db.rollback()
            videos.fail(account_id, video_id)
            return
        raise


@handler("scanner.transmit")
def scanner_transmit(db: Session, job: Job) -> None:
    """Send one Scanner collection to AynPulse (phase 7): attribute, deliver, or queue for
    review. On the last failed attempt the collection is marked failed (agent can resend)."""
    import uuid

    from app.scanner import transmit
    try:
        account_id = uuid.UUID(job.payload["account_id"])
        session_id = uuid.UUID(job.payload["session_id"])
    except (KeyError, ValueError) as e:
        raise PermanentJobError("malformed scanner.transmit payload") from e
    try:
        transmit.run(db, account_id, session_id)
    except Exception:
        if job.attempts >= job.max_attempts:
            db.rollback()
            transmit.fail(db, account_id, session_id)
            return
        raise


@handler("social.sync")
def social_sync(db: Session, job: Job) -> None:
    import uuid

    from app.social.sync import start
    try:
        source_id = uuid.UUID(job.payload["source_id"])
    except (KeyError, ValueError, TypeError) as e:
        raise PermanentJobError("social.sync needs source_id") from e
    sync = start(db, source_id, trigger=job.payload.get("trigger", "schedule"))
    if sync is not None:
        log.info("social_sync", extra={"sync_id": str(sync.id), "status": sync.status,
                                       "provider": sync.provider})


@handler("social.poll")
def social_poll(db: Session, job: Job) -> None:
    import uuid

    from app.social.sync import poll
    try:
        sync_id = uuid.UUID(job.payload["sync_id"])
    except (KeyError, ValueError, TypeError) as e:
        raise PermanentJobError("social.poll needs sync_id") from e
    poll(db, sync_id)
