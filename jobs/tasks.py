import logging
from decimal import Decimal

from config.celery import app

from . import providers
from .models import Job

logger = logging.getLogger(__name__)


@app.task(bind=True)
def process_job(self, job_id, max_retries=0, replicas=1):
    """Generate the images for a job and record the outcome.

    A, B, C, D: 1, 2, 3, 4
    A (crashsed)
    1 (pending)
    B, C, D - > 1

    State flow: pending -> processing -> completed | failed.

    No retries: any provider failure marks the job failed (the provider
    distinguishes retryable vs not, but retries are out of scope by design).
    """
    try:
        job = Job.objects.get(pk=job_id)
    except Job.DoesNotExist:
        logger.warning("process_job: job %s no longer exists", job_id)
        return

    # task_acks_late + task_reject_on_worker_lost can redeliver this task after
    # a worker crash. If the job already finished, don't redo the work.
    if job.status == Job.Status.COMPLETED:
        logger.info("process_job: job %s already completed, skipping", job_id)
        return

    job.status = Job.Status.PROCESSING
    job.save(update_fields=["status", "updated_at"])

    image_urls = []
    total_cost = Decimal("0")
    try:
        for _ in range(job.num_images):
            result = providers.generate(job.prompt)
            image_urls.append(result.image_url)
            # str() first so we don't inherit binary float noise into the Decimal.
            total_cost += Decimal(str(result.cost_usd))
    except Exception as exc:
        job.status = Job.Status.FAILED
        job.error = f"{type(exc).__name__}: {exc}"
        job.save(update_fields=["status", "error", "updated_at"])
        logger.warning("process_job: job %s failed: %s", job_id, exc)
        return

    job.result_urls = image_urls
    job.total_cost_usd = total_cost
    job.status = Job.Status.COMPLETED
    job.error = ""
    job.save(
        update_fields=["result_urls", "total_cost_usd", "status", "error", "updated_at"]
    )
    logger.info(
        "process_job: job %s completed with %d image(s)", job_id, len(image_urls)
    )
