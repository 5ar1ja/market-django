from typing import Any, Dict

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.translation import gettext as _

from rest_framework.serializers import (
    CharField,
    EmailField,
    ModelSerializer,
    Serializer,
    ValidationError,
)
from rest_framework.validators import UniqueValidator

from apps.auths.models import (
    CustomUser,
    EMAIL_MAX_LENGTH,
)


class LowercaseEmailField(EmailField):
    """Email field that normalizes input to lowercase before validation."""

    def to_internal_value(self, data: Any) -> str:
        return super().to_internal_value(data).lower()


class UserLoginSerializer(Serializer):
    email = LowercaseEmailField(required=True, max_length=EMAIL_MAX_LENGTH)
    password = CharField(
        required=True,
        write_only=True,
    )

    class Meta:
        fields = ["email", "password"]

    def validate(self, attrs: Dict[str, Any]) -> Dict[str, Any]:
        email: str = attrs.get("email", "")
        password: str = attrs.get("password", "")

        if not email or not password:
            raise ValidationError(_("Email and password are required."))

        user: CustomUser | None = CustomUser.objects.filter(email__iexact=email).first()

        if not user or not user.check_password(raw_password=password):
            raise ValidationError(_("Invalid email or password."))

        if not user.is_active:
            raise ValidationError(_("User account is disabled."))

        attrs["user"] = user

        return super().validate(attrs)


class UserBaseSerializer(ModelSerializer):
    email = LowercaseEmailField(
        max_length=EMAIL_MAX_LENGTH,
        validators=[UniqueValidator(queryset=CustomUser.objects.all())],
    )

    class Meta:
        model = CustomUser
        fields = "__all__"
        extra_kwargs = {
            "password": {"write_only": True},
        }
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
            "preferred_language",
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
        fields = [
            "email",
            "password",
            "first_name",
            "last_name",
            "phone_number",
            "preferred_language",
        ]

    def validate(self, attrs: Dict[str, Any]) -> Dict[str, Any]:
        candidate = CustomUser(
            email=attrs.get("email", ""),
            first_name=attrs.get("first_name", ""),
            last_name=attrs.get("last_name", ""),
        )
        try:
            validate_password(attrs["password"], user=candidate)
        except DjangoValidationError as exc:
            raise ValidationError({"password": list(exc.messages)})
        return super().validate(attrs)

    def create(self, validated_data: Dict[str, Any]) -> CustomUser:
        return CustomUser.objects.create_user(**validated_data)


class UserUpdateSerializer(UserBaseSerializer):
    password = CharField(
        write_only=True,
        required=False,
    )

    class Meta(UserBaseSerializer.Meta):
        fields = [
            "email",
            "password",
            "first_name",
            "last_name",
            "phone_number",
            "preferred_language",
        ]

    def validate_password(self, value: str) -> str:
        validate_password(value, user=self.instance)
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
        validate_password(value, user=self.context["request"].user)
        return value
