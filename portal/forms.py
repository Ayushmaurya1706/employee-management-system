import re
from django import forms
from django.utils.html import strip_tags
from django.contrib.auth.hashers import make_password
from .models import LeaveApplication, Employee


# ── Helpers ───────────────────────────────────────────────────────────────────
def _strip_xss(value: str) -> str:
    """Remove all HTML/script tags and normalize whitespace."""
    if not value:
        return value
    return strip_tags(value).strip()


class EmployeeForm(forms.ModelForm):
    class Meta:
        model = Employee
        fields = [
            'Employee_ID',
            'Emp_name',
            'Department',
            'Designation',
            'Work_Mode',
            'Status',
            'Username',
            'Password',
        ]
        widgets = {
            'Employee_ID': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. TN-105',
                'required': 'required'
            }),
            'Emp_name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Full Name',
                'required': 'required'
            }),
            'Department': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. Engineering, HR, Marketing',
                'required': 'required'
            }),
            'Designation': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g. Software Engineer, HR Specialist',
                'required': 'required'
            }),
            'Work_Mode': forms.Select(
                choices=[
                    ('Hybrid', 'Hybrid'),
                    ('Remote', 'Remote'),
                    ('On-site', 'On-site')
                ],
                attrs={'class': 'form-control', 'required': 'required'}
            ),
            'Status': forms.Select(
                choices=[
                    ('Active', 'Active'),
                    ('On Leave', 'On Leave'),
                    ('Probation', 'Probation'),
                    ('Inactive', 'Inactive')
                ],
                attrs={'class': 'form-control', 'required': 'required'}
            ),
            'Username': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Unique Username',
                'required': 'required',
                'autocomplete': 'off'
            }),
            'Password': forms.PasswordInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter Password',
                'required': 'required'
            }),
        }

    def save(self, commit=True):
        instance = super().save(commit=False)
        raw_password = self.cleaned_data.get('Password')
        # Only update password if a new one was actually supplied
        if raw_password and not raw_password.startswith(('pbkdf2_sha256$', 'argon2', 'bcrypt')):
            instance.Password = make_password(raw_password)
        elif not raw_password and instance.pk:
            # Editing: preserve the existing hashed password
            instance.Password = Employee.objects.get(pk=instance.pk).Password
        if commit:
            instance.save()
        return instance

    def clean_Username(self):
        username = self.cleaned_data.get('Username', '').strip()
        if not username:
            raise forms.ValidationError('Username is required.')
        # Sanitize – only alphanumeric, dots, underscores, hyphens allowed
        if not re.match(r'^[\w.\-]+$', username):
            raise forms.ValidationError('Username may only contain letters, numbers, dots, underscores, or hyphens.')
        # Check uniqueness, excluding the current instance if editing
        qs = Employee.objects.filter(Username__iexact=username)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError(f'Username "{username}" already exists.')
        return username

    def clean_Employee_ID(self):
        emp_id = self.cleaned_data.get('Employee_ID', '').strip()
        if not emp_id:
            raise forms.ValidationError('Employee ID is required.')
        if not re.match(r'^[A-Za-z0-9\-]+$', emp_id):
            raise forms.ValidationError('Employee ID may only contain letters, numbers, or hyphens (e.g. TN-105).')
        qs = Employee.objects.filter(Employee_ID__iexact=emp_id)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError(f'Employee ID "{emp_id}" already exists.')
        return emp_id

    def clean_Emp_name(self):
        return _strip_xss(self.cleaned_data.get('Emp_name', ''))

    def clean_Department(self):
        return _strip_xss(self.cleaned_data.get('Department', ''))

    def clean_Designation(self):
        return _strip_xss(self.cleaned_data.get('Designation', ''))


class LeaveApplicationForm(forms.ModelForm):

    class Meta:
        model = LeaveApplication
        fields = [
            'leave_type',
            'start_date',
            'end_date',
            'reason'
        ]

        widgets = {
            'leave_type': forms.Select(
                attrs={'class': 'form-control'}
            ),
            'start_date': forms.DateInput(
                attrs={'type': 'date', 'class': 'form-control'}
            ),
            'end_date': forms.DateInput(
                attrs={'type': 'date', 'class': 'form-control'}
            ),
            'reason': forms.Textarea(
                attrs={'rows': 4, 'class': 'form-control', 'placeholder': 'Briefly explain the reason for your leave request...'}
            ),
        }

    def clean_reason(self):
        return _strip_xss(self.cleaned_data.get('reason', ''))