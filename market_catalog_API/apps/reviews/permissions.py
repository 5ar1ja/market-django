from rest_framework.permissions import SAFE_METHODS, BasePermission


class IsReviewAuthorOrReadOnly(BasePermission):
    message = "Only the author of this review can change it."

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        if request.method == "DELETE" and request.user.is_staff:
            return True
        return obj.user_id == request.user.id
