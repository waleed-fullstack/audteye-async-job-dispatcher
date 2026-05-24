import uuid

from django.db import models


class Job(models.Model):
    """An image-generation job. Created via the API, processed by a Celery worker."""

    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        PROCESSING = 'processing', 'Processing'
        COMPLETED = 'completed', 'Completed'
        FAILED = 'failed', 'Failed'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    user_id = models.CharField(max_length=255)
    prompt = models.TextField()
    num_images = models.PositiveSmallIntegerField(default=1)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )

    idempotency_key = models.CharField(max_length=255, null=True, blank=True)

    result_urls = models.JSONField(default=list, blank=True)
    total_cost_usd = models.DecimalField(
        max_digits=8, decimal_places=4, null=True, blank=True
    )
    error = models.TextField(blank=True, default='')

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            # Idempotency keys are unique per user. Partial: rows without a key
            # (null) are exempt, so non-idempotent creates aren't constrained.
            models.UniqueConstraint(
                fields=['user_id', 'idempotency_key'],
                name='uniq_user_idempotency_key',
                condition=models.Q(idempotency_key__isnull=False),
            ),
            # Enforce the 1-4 image bound at the database level too.
            models.CheckConstraint(
                condition=models.Q(num_images__gte=1) & models.Q(num_images__lte=4),
                name='num_images_between_1_and_4',
            ),
        ]
        indexes = [
            # Production query pattern: a user's jobs, newest first.
            models.Index(fields=['user_id', '-created_at'], name='idx_job_user_created'),
        ]

    def __str__(self):
        return f'Job {self.id} ({self.status})'
