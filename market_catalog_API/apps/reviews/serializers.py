from rest_framework import serializers
from rest_framework.validators import UniqueTogetherValidator

from apps.reviews.models import Review


class ReviewSerializer(serializers.ModelSerializer):
    user = serializers.HiddenField(default=serializers.CurrentUserDefault())
    author = serializers.EmailField(source="user.email", read_only=True)

    class Meta:
        model = Review
        fields = (
            "id",
            "user",
            "author",
            "product",
            "rating",
            "comment",
            "is_approved",
            "created_at",
        )
        read_only_fields = ("is_approved", "created_at")
        validators = [
            UniqueTogetherValidator(
                queryset=Review.objects.all(),
                fields=("user", "product"),
                message="You have already reviewed this product.",
            ),
        ]

    def validate_product(self, product):
        if self.instance is not None and product != self.instance.product:
            raise serializers.ValidationError(
                "A review cannot be moved to another product."
            )
        return product
