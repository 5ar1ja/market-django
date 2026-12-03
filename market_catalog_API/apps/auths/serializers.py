from typing import Any, Dict, __all__  # noqa: I001

from django.contrib.auth.password_validation import validate_password
from django.utils.translation import gettext as _

from rest_framework.serializers import (
    CharField,
    EmailField,
    ModelSerializer,
    Serializer,
    ValidationError,
)

from apps.auths.models import (
    CustomUser,
    EMAIL_MAX_LENGTH,
    FIRST_NAME_MAX_LENGTH,
    LAST_NAME_MAX_LENGTH,
    PHONE_NUMBER_MAX_LENGTH,
)


class UserLoginSerializer(Serializer):
    email = EmailField(required=True, max_length=EMAIL_MAX_LENGTH)
    password = CharField(
        required=True,
        write_only=True,
    )

    class Meta:
        fields = ["email", "password"]

    def validate_email(self, value: str) -> str:
        return value.lower()

    def validate(self, attrs: Dict[str, Any]) -> Dict[str, Any]:
        email: str = attrs.get("email")
        password: str = attrs.get("password")

        user: CustomUser | None = CustomUser.objects.filter(email=email).first()

        if not email or not password:
            raise ValidationError(_("Email and password are required."))

        if not user:
            raise ValidationError(_("Invalid email or password."))

        if not user.check_password(raw_password=password):
            raise ValidationError(_("Invalid email or password."))

        attrs["user"] = user

        return super().validate(attrs)


class UserBaseSerializer(ModelSerializer):
    class Meta:
        model = CustomUser
        fields = __all__
        read_only_fields = [
            "id",
            "is_active",
            "is_staff",
            "is_superuser",
            "created_at",
            "updated_at",
        ]


class UserListSerializer(UserBaseSerializer):
    class Meta(UserBaseSerializer.Meta):
        fields = ["id", "email", "first_name", "last_name"]


class UserDetailSerializer(UserBaseSerializer):
    class Meta(UserBaseSerializer.Meta):
        fields = [
            "id",
            "email",
            "first_name",
            "last_name",
            "phone_number",
            "is_active",
            "is_staff",
            "is_superuser",
            "created_at",
            "updated_at",
        ]


class UserCreateSerializer(UserBaseSerializer):
    password = CharField(
        write_only=True,
        required=True,
    )

    class Meta(UserBaseSerializer.Meta):
        fields = ["email", "password", "first_name", "last_name", "phone_number"]

    def create(self, validated_data: Dict[str, Any]) -> CustomUser:
        return CustomUser.objects.create_user(**validated_data)


class UserUpdateSerializer(UserBaseSerializer):
    password = CharField(
        write_only=True,
        required=False,
    )

    class Meta(UserBaseSerializer.Meta):
        fields = ["email", "password", "first_name", "last_name", "phone_number"]

    def validate_password(self, value: str) -> str:
        validate_password(value)
        return value

    def update(self, instance: CustomUser, validated_data: Dict[str, Any]) -> CustomUser:
        password = validated_data.pop("password", None)
        for field, value in validated_data.items():
            setattr(instance, field, value)
        if password:
            instance.set_password(password)
        instance.save()
        return instance

class UserPasswordUpdateSerializer(Serializer):
    old_password = CharField(
        write_only=True,
        required=True,
    )
    new_password = CharField(
        write_only=True,
        required=True,
    )

    class Meta:
        fields = ["old_password", "new_password"]

    def validate_old_password(self, value: str) -> str:
        user: CustomUser = self.context["request"].user
        if not user.check_password(value):
            raise ValidationError(_("Old password is incorrect."))
        return value

    def validate_new_password(self, value: str) -> str:
        validate_password(value)
        return value
