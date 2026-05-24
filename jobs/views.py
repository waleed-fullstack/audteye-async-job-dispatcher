from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .models import Job
from .serializers import JobCreateSerializer, JobSerializer
from .tasks import process_job


def health(request):
    return JsonResponse({"ok": True})


@api_view(['POST'])
def create_job(request):
    """
    POST /api/jobs/
    Body: {"user_id": "...", "prompt": "...", "num_images": 1-4}
    Optional header: Idempotency-Key

    Creates a job, enqueues it for processing, and returns the job.
    Replaying with the same Idempotency-Key returns the original job (200).
    """
    serializer = JobCreateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data

    idempotency_key = request.headers.get('Idempotency-Key') or None

    # Fast path: a prior request with this key already created the job.
    if idempotency_key:
        existing = Job.objects.filter(
            user_id=data['user_id'], idempotency_key=idempotency_key
        ).first()
        if existing:
            return Response(JobSerializer(existing).data, status=status.HTTP_200_OK)

    try:
        with transaction.atomic():
            job = Job.objects.create(
                user_id=data['user_id'],
                prompt=data['prompt'],
                num_images=data['num_images'],
                idempotency_key=idempotency_key,
            )
            # Enqueue only after the row is committed, so the worker can never
            # read a job that isn't there yet.
            transaction.on_commit(lambda: process_job.delay(str(job.id)))
    except IntegrityError:
        # Concurrent request with the same key won the race — return its job.
        job = Job.objects.get(
            user_id=data['user_id'], idempotency_key=idempotency_key
        )
        return Response(JobSerializer(job).data, status=status.HTTP_200_OK)

    return Response(JobSerializer(job).data, status=status.HTTP_201_CREATED)


@api_view(['GET'])
def get_job(request, job_id):
    """GET /api/jobs/{job_id}/ — current status, and result URLs when complete."""
    try:
        job = Job.objects.get(pk=job_id)
    except (Job.DoesNotExist, ValidationError, ValueError):
        return Response({"error": "not found"}, status=status.HTTP_404_NOT_FOUND)
    return Response(JobSerializer(job).data)
