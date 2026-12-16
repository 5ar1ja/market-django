from typing import Any

from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils.translation import gettext as _

from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAdminUser, IsAuthenticated
from rest_framework.request import Request as DRFRequest
from rest_framework.response import Response as DRFResponse
from rest_framework.status import HTTP_200_OK, HTTP_201_CREATED, HTTP_204_NO_CONTENT
from rest_framework.viewsets import ViewSet
from rest_framework_simplejwt.tokens import RefreshToken

from apps.auths.models import CustomUser
from apps.auths.permissions import IsUserOwner
from apps.auths.serializers import (
    UserBaseSerializer,
    UserCreateSerializer,
    UserDetailSerializer,
    UserListSerializer,
    UserLoginSerializer,
    UserPasswordUpdateSerializer,
    UserUpdateSerializer,
)
from apps.auths.tasks import send_password_changed_email


def _schedule_password_changed_email(user_id: int) -> None:
    transaction.on_commit(
        lambda: send_password_changed_email.apply_async(
            args=[user_id], countdown=10
        ),
        robust=True,
    )


class UserViewSet(ViewSet):
    """
    A viewset for managing users.
    """

    queryset = CustomUser.objects.all()
    serializer_class = UserBaseSerializer
    permission_classes = [IsAuthenticated]
    lookup_value_regex = r"\d+"

    def _get_user_object(self, request: DRFRequest) -> CustomUser:
        lookup_field = getattr(self, "lookup_field", "pk")
        lookup_value = self.kwargs.get(lookup_field)
        try:
            user = get_object_or_404(self.queryset.all(), pk=lookup_value)
        except (ValueError, TypeError) as exc:
            raise Http404 from exc
        self.check_object_permissions(request, user)
        return user

    def get_permissions(self):
        if self.action in ["create", "login"]:
            return [AllowAny()]
        if self.action in ["list", "destroy"]:
            return [IsAdminUser()]
        if self.action in ["retrieve", "update", "partial_update", "details", "delete"]:
            return [IsAuthenticated(), IsUserOwner()]
        return super().get_permissions()

    def create(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        serializer = UserCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        refresh = RefreshToken.for_user(user)
        return DRFResponse(
            {
                "user": UserListSerializer(user).data,
                "refresh": str(refresh),
                "access": str(refresh.access_token),
            },
            status=HTTP_201_CREATED,
        )

    @action(detail=False, methods=["post"], url_path="login")
    def login(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        serializer = UserLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        refresh = RefreshToken.for_user(user)
        return DRFResponse(
            {
                "user": UserListSerializer(user).data,
                "refresh": str(refresh),
                "access": str(refresh.access_token),
            },
            status=HTTP_200_OK,
        )

    @action(detail=False, methods=["get"], url_path="me")
    def me(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        user = request.user
        serializer = UserDetailSerializer(user)
        return DRFResponse(serializer.data, status=HTTP_200_OK)

    def retrieve(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        return self.details(request, *args, **kwargs)

    def update(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        user = self._get_user_object(request)
        serializer = UserUpdateSerializer(
            user,
            data=request.data,
            partial=request.method == "PATCH",
        )
        serializer.is_valid(raise_exception=True)
        password_changed = "password" in serializer.validated_data
        serializer.save()
        if password_changed:
            _schedule_password_changed_email(user.pk)
        return DRFResponse(serializer.data, status=HTTP_200_OK)

    def partial_update(
        self, request: DRFRequest, *args: Any, **kwargs: Any
    ) -> DRFResponse:
        return self.update(request, *args, **kwargs)

    def destroy(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        user = self._get_user_object(request)
        user.delete()
        return DRFResponse(status=HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["delete"], url_path="delete")
    def delete(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        user = self._get_user_object(request)
        if user != request.user:
            raise PermissionDenied(
                _("You do not have permission to delete this user's account.")
            )
        user.delete()
        return DRFResponse(
            {"detail": _("User deleted successfully.")}, status=HTTP_204_NO_CONTENT
        )

    def list(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        users = self.queryset.all()
        serializer = UserListSerializer(users, many=True)
        return DRFResponse(serializer.data, status=HTTP_200_OK)

    @action(detail=True, methods=["get"], url_path="details")
    def details(self, request: DRFRequest, *args: Any, **kwargs: Any) -> DRFResponse:
        user = self._get_user_object(request)
        serializer = UserDetailSerializer(user)
        return DRFResponse(serializer.data, status=HTTP_200_OK)

    @action(detail=False, methods=["put"], url_path="update-password")
    def update_password(
        self, request: DRFRequest, *args: Any, **kwargs: Any
    ) -> DRFResponse:
        user = request.user
        serializer = UserPasswordUpdateSerializer(
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        user.set_password(serializer.validated_data["new_password"])
        user.save()
        _schedule_password_changed_email(user.pk)
        return DRFResponse(
            {"detail": _("Password updated successfully.")}, status=HTTP_200_OK
        )
