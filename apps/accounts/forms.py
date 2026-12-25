"""Forms for authentication, password reset, profile updates, and RBAC administration."""
from django import forms
from django.contrib.auth import password_validation

from .models import Permission, Role, User, UserRole


class BootstrapFormMixin:
    """Apply consistent Bootstrap 5 classes to form widgets."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                widget.attrs.setdefault("class", "form-check-input")
            elif isinstance(widget, forms.CheckboxSelectMultiple):
                pass
            elif isinstance(widget, forms.Select):
                widget.attrs.setdefault("class", "form-select")
            else:
                widget.attrs.setdefault("class", "form-control")


class LoginForm(BootstrapFormMixin, forms.Form):
    identifier = forms.CharField(
        label="Username or Email",
        max_length=150,
        widget=forms.TextInput(
            attrs={"placeholder": "Enter username or email", "autofocus": True, "autocomplete": "username"}
        ),
    )
    password = forms.CharField(
        label="Password",
        widget=forms.PasswordInput(
            attrs={"placeholder": "Enter your password", "autocomplete": "current-password"}
        ),
    )
    remember_me = forms.BooleanField(label="Keep me signed in on this device", required=False)


class ForgotPasswordForm(BootstrapFormMixin, forms.Form):
    email = forms.EmailField(
        label="University Email Address",
        widget=forms.EmailInput(
            attrs={"placeholder": "name@amu.edu.et", "autocomplete": "email", "autofocus": True}
        ),
    )


class ResetPasswordConfirmForm(BootstrapFormMixin, forms.Form):
    new_password1 = forms.CharField(
        label="New Password",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    new_password2 = forms.CharField(
        label="Confirm New Password",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_new_password1(self):
        pw = self.cleaned_data.get("new_password1")
        if pw:
            password_validation.validate_password(pw, user=self.user)
        return pw

    def clean(self):
        cleaned = super().clean()
        p1 = cleaned.get("new_password1")
        p2 = cleaned.get("new_password2")
        if p1 and p2 and p1 != p2:
            self.add_error("new_password2", "The two password fields did not match.")
        return cleaned


class PasswordChangeSecureForm(BootstrapFormMixin, forms.Form):
    current_password = forms.CharField(
        label="Current Password",
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )
    new_password1 = forms.CharField(
        label="New Password",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    new_password2 = forms.CharField(
        label="Confirm New Password",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_current_password(self):
        pw = self.cleaned_data.get("current_password")
        if not self.user.check_password(pw):
            raise forms.ValidationError("Your current password is incorrect.")
        return pw

    def clean_new_password1(self):
        pw = self.cleaned_data.get("new_password1")
        if pw:
            password_validation.validate_password(pw, user=self.user)
        return pw

    def clean(self):
        cleaned = super().clean()
        p1 = cleaned.get("new_password1")
        p2 = cleaned.get("new_password2")
        curr = cleaned.get("current_password")
        if p1 and p2 and p1 != p2:
            self.add_error("new_password2", "The two new passwords did not match.")
        if curr and p1 and curr == p1:
            self.add_error("new_password1", "New password must be different from your current password.")
        return cleaned


class ProfileUpdateForm(BootstrapFormMixin, forms.ModelForm):
    avatar_upload = forms.FileField(
        required=False,
        label="Profile Picture (JPG, PNG, WebP — max 2 MB)",
        widget=forms.ClearableFileInput(
            attrs={"accept": "image/jpeg,image/png,image/webp"}
        ),
    )
    remove_avatar = forms.BooleanField(
        required=False,
        label="Remove current profile picture",
    )

    class Meta:
        model = User
        fields = ("first_name", "middle_name", "last_name", "phone")


class AdminUserCreateForm(BootstrapFormMixin, forms.ModelForm):
    password = forms.CharField(
        label="Initial Password",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text="Minimum 10 characters. User will be prompted to change it on first login.",
    )
    roles = forms.ModelMultipleChoiceField(
        queryset=Role.objects.all(),
        required=True,
        widget=forms.CheckboxSelectMultiple,
        label="Assign Role(s)",
    )
    must_change_password = forms.BooleanField(
        initial=True, required=False, label="Require password change on first login"
    )

    class Meta:
        model = User
        fields = ("username", "email", "first_name", "middle_name", "last_name", "phone", "is_active")

    def clean_password(self):
        pw = self.cleaned_data.get("password")
        temp_user = User(
            username=self.cleaned_data.get("username", ""),
            email=self.cleaned_data.get("email", ""),
            first_name=self.cleaned_data.get("first_name", ""),
            last_name=self.cleaned_data.get("last_name", ""),
        )
        password_validation.validate_password(pw, user=temp_user)
        return pw


class AdminUserEditForm(BootstrapFormMixin, forms.ModelForm):
    roles = forms.ModelMultipleChoiceField(
        queryset=Role.objects.all(),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label="Assigned Role(s)",
    )
    reset_lockout = forms.BooleanField(
        required=False,
        label="Clear failed login counter and unlock account",
    )
    avatar_upload = forms.FileField(
        required=False,
        label="Profile Picture (optional, JPG/PNG/WebP)",
        widget=forms.ClearableFileInput(
            attrs={"accept": "image/jpeg,image/png,image/webp"}
        ),
    )
    remove_avatar = forms.BooleanField(
        required=False,
        label="Remove current profile picture",
    )

    class Meta:
        model = User
        fields = (
            "email",
            "first_name",
            "middle_name",
            "last_name",
            "phone",
            "is_active",
            "must_change_password",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields["roles"].initial = Role.objects.filter(
                user_assignments__user=self.instance,
                user_assignments__scope_type=UserRole.ScopeType.GLOBAL,
            )


class RolePermissionUpdateForm(forms.Form):
    permissions = forms.ModelMultipleChoiceField(
        queryset=Permission.objects.all().order_by("module", "code"),
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )
