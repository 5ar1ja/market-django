from functools import partial

from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.viewsets import ViewSet

from apps.reviews.models import Review
from apps.reviews.permissions import IsReviewAuthorOrReadOnly
from apps.reviews.serializers import ReviewSerializer
from apps.reviews.tasks import notify_admins_about_new_review


class ReviewViewSet(ViewSet):
    permission_classes = (IsReviewAuthorOrReadOnly,)
    lookup_value_regex = r"\d+"

    def get_queryset(self):
        queryset = Review.objects.select_related("user", "product")
        user = self.request.user
        if user.is_staff:
            return queryset
        if user.is_authenticated:
            return queryset.filter(Q(is_approved=True) | Q(user=user))
        return queryset.filter(is_approved=True)

    def get_object(self, pk):
        review = get_object_or_404(self.get_queryset(), pk=pk)
        self.check_object_permissions(self.request, review)
        return review

    def list(self, request):
        queryset = self.get_queryset()
        product_id = request.query_params.get("product")
        if product_id is not None:
            if not product_id.isdecimal():
                raise ValidationError(
                    {"product": "A valid product id is required."}
                )
            queryset = queryset.filter(product_id=product_id)
        serializer = ReviewSerializer(queryset, many=True)
        return Response(serializer.data)

    def create(self, request):
        serializer = ReviewSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        review = serializer.save(is_approved=False)
        transaction.on_commit(
            partial(notify_admins_about_new_review.delay, review.pk),
            robust=True,
        )
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def retrieve(self, request, pk=None):
        serializer = ReviewSerializer(self.get_object(pk))
        return Response(serializer.data)

    def update(self, request, pk=None):
        return self._save_changes(request, pk, partial=False)

    def partial_update(self, request, pk=None):
        return self._save_changes(request, pk, partial=True)

    def destroy(self, request, pk=None):
        self.get_object(pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    def _save_changes(self, request, pk, partial):
        serializer = ReviewSerializer(
            self.get_object(pk),
            data=request.data,
            partial=partial,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)
