"""Forms for student registration, updates, and academic status changes."""
from django import forms
from django.utils import timezone

from apps.academics.models import Department, Program, Semester
from apps.accounts.forms import BootstrapFormMixin
from apps.accounts.models import User

from .models import Student


class StudentRegistrationForm(BootstrapFormMixin, forms.Form):
    # Account fields
    username = forms.CharField(max_length=150, label="Portal Username")
    email = forms.EmailField(label="Email Address")
    first_name = forms.CharField(max_length=150, label="First Name")
    middle_name = forms.CharField(max_length=100, required=False, label="Middle / Father's Name")
    last_name = forms.CharField(max_length=150, label="Last / Grandfather's Name")
    phone = forms.CharField(max_length=30, required=False, label="Phone Number")

    # Academic placement
    department = forms.ModelChoiceField(
        queryset=Department.objects.filter(is_active=True).select_related("college"),
        label="Department",
    )
    program = forms.ModelChoiceField(
        queryset=Program.objects.filter(is_active=True).select_related("department"),
        label="Academic Program",
    )
    admission_year = forms.IntegerField(
        min_value=2000,
        max_value=2100,
        initial=lambda: timezone.now().year,
        label="Admission Year",
    )
    entry_semester = forms.ModelChoiceField(
        queryset=Semester.objects.select_related("academic_year"),
        required=False,
        label="Entry Semester",
    )
    current_year_level = forms.IntegerField(
        min_value=1, max_value=7, initial=1, label="Year Level"
    )

    # Personal & emergency details
    gender = forms.ChoiceField(
        choices=[("", "---------")] + list(Student.Gender.choices), required=False
    )
    date_of_birth = forms.DateField(
        required=False, widget=forms.DateInput(attrs={"type": "date"})
    )
    nationality = forms.CharField(max_length=80, required=False, initial="Ethiopian")
    region = forms.CharField(max_length=100, required=False)
    address = forms.CharField(max_length=255, required=False)
    emergency_contact_name = forms.CharField(max_length=150, required=False, label="Emergency Contact Name")
    emergency_contact_phone = forms.CharField(max_length=30, required=False, label="Emergency Contact Phone")
    emergency_contact_relation = forms.CharField(max_length=60, required=False, label="Relationship")
    photo = forms.FileField(
        required=False,
        label="Student Photograph (JPG, PNG, WebP — max 2 MB)",
        widget=forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}),
    )

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("A user with this username already exists.")
        return username

    def clean_email(self):
        email = self.cleaned_data["email"].strip()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("A user with this email address already exists.")
        return email

    def clean(self):
        cleaned = super().clean()
        dept = cleaned.get("department")
        program = cleaned.get("program")
        if dept and program and program.department_id != dept.pk:
            self.add_error("program", "Selected program does not belong to the chosen department.")
        return cleaned


class StudentEditForm(BootstrapFormMixin, forms.ModelForm):
    first_name = forms.CharField(max_length=150, label="First Name")
    middle_name = forms.CharField(max_length=100, required=False, label="Middle / Father's Name")
    last_name = forms.CharField(max_length=150, label="Last / Grandfather's Name")
    email = forms.EmailField(label="Email Address")
    phone = forms.CharField(max_length=30, required=False, label="Phone Number")
    photo_upload = forms.FileField(
        required=False,
        label="Replace Photograph (optional, JPG/PNG/WebP)",
        widget=forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}),
    )

    class Meta:
        model = Student
        fields = (
            "department",
            "program",
            "admission_year",
            "entry_semester",
            "current_year_level",
            "gender",
            "date_of_birth",
            "nationality",
            "region",
            "address",
            "emergency_contact_name",
            "emergency_contact_phone",
            "emergency_contact_relation",
        )
        widgets = {"date_of_birth": forms.DateInput(attrs={"type": "date"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["department"].queryset = Department.objects.filter(is_active=True)
        self.fields["program"].queryset = Program.objects.filter(is_active=True)
        if self.instance.pk and self.instance.user_id:
            u = self.instance.user
            self.fields["first_name"].initial = u.first_name
            self.fields["middle_name"].initial = u.middle_name
            self.fields["last_name"].initial = u.last_name
            self.fields["email"].initial = u.email
            self.fields["phone"].initial = u.phone

    def clean_email(self):
        email = self.cleaned_data["email"].strip()
        qs = User.objects.filter(email__iexact=email)
        if self.instance.pk and self.instance.user_id:
            qs = qs.exclude(pk=self.instance.user_id)
        if qs.exists():
            raise forms.ValidationError("Another user already uses this email address.")
        return email

    def clean(self):
        cleaned = super().clean()
        dept = cleaned.get("department")
        program = cleaned.get("program")
        if dept and program and program.department_id != dept.pk:
            self.add_error("program", "Selected program does not belong to the chosen department.")
        return cleaned


class StudentStatusChangeForm(BootstrapFormMixin, forms.Form):
    new_status = forms.ChoiceField(choices=Student.AcademicStatus.choices, label="New Academic Status")
    semester = forms.ModelChoiceField(
        queryset=Semester.objects.select_related("academic_year"),
        required=False,
        label="Effective Semester",
    )
    reason = forms.CharField(
        label="Reason / Authorization Note",
        widget=forms.Textarea(attrs={"rows": 3, "placeholder": "State the academic reason or decision reference..."}),
    )
