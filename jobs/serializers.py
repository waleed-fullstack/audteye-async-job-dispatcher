from rest_framework import serializers

from .models import Job


class JobCreateSerializer(serializers.Serializer):
    """Validates the POST /api/jobs/ request body."""

    user_id = serializers.CharField(max_length=255)
    prompt = serializers.CharField(allow_blank=False, trim_whitespace=True)
    num_images = serializers.IntegerField(min_value=1, max_value=4, default=1)


class JobSerializer(serializers.ModelSerializer):
    """Read representation returned by the create and retrieve endpoints."""

    class Meta:
        model = Job
        fields = [
            'id',
            'user_id',
            'prompt',
            'num_images',
            'status',
            'result_urls',
            'total_cost_usd',
            'error',
            'created_at',
            'updated_at',
        ]
        read_only_fields = fields
