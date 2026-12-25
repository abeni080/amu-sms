"""RBAC decorators and class-based view mixins."""
from functools import wraps

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied


def role_required(*role_codes: str):
    """Allow view access only to authenticated active users with at least one role."""

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if not request.user.is_active or not request.user.has_role(*role_codes):
                raise PermissionDenied("You do not have the required role for this page.")
            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorator


def permission_required(*perm_codes: str):
    """Allow view access only to users possessing all listed RBAC permission codes."""

    def decorator(view_func):
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if not request.user.is_active:
                raise PermissionDenied("Account is inactive.")
            if not all(request.user.has_perm_code(code) for code in perm_codes):
                raise PermissionDenied("You do not have permission to perform this action.")
            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorator


class RoleRequiredMixin(LoginRequiredMixin):
    """CBV mixin enforcing role-based access control."""

    allowed_roles: tuple[str, ...] = ()

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if self.allowed_roles and not request.user.has_role(*self.allowed_roles):
            messages.error(request, "You do not have permission to access that section.")
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)


class PermissionRequiredMixin(LoginRequiredMixin):
    """CBV mixin enforcing fine-grained RBAC permission codes."""

    required_permissions: tuple[str, ...] = ()

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if not all(request.user.has_perm_code(p) for p in self.required_permissions):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)
