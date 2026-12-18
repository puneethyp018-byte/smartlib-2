from django import forms
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from django.db import transaction

from .models import Department, Profile

User = get_user_model()


class LoginForm(forms.Form):
    role = forms.ChoiceField(choices=Profile.ROLE_CHOICES, widget=forms.HiddenInput)
    member_id = forms.CharField(max_length=20, label="ID")
    password = forms.CharField(widget=forms.PasswordInput)
    remember = forms.BooleanField(required=False, initial=True, label="Keep me signed in")

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user = None
        super().__init__(*args, **kwargs)
        self.fields["member_id"].widget.attrs.update({"autofocus": True, "autocomplete": "username"})
        self.fields["password"].widget.attrs.update({"autocomplete": "current-password"})

    def clean(self):
        data = super().clean()
        member_id = (data.get("member_id") or "").strip().upper()
        password = data.get("password")
        role = data.get("role")
        if not (member_id and password and role):
            return data
        user = authenticate(self.request, username=member_id, password=password)
        if user is None:
            raise forms.ValidationError("Wrong ID or password.")
        profile = getattr(user, "profile", None)
        if profile is None or profile.role != role:
            label = dict(Profile.ROLE_CHOICES)[role]
            raise forms.ValidationError(f"This account is not a {label} account. Pick the right tab.")
        self.user = user
        return data


class MemberForm(forms.Form):
    first_name = forms.CharField(max_length=60)
    last_name = forms.CharField(max_length=60, required=False)
    email = forms.EmailField(required=False, help_text="Due alerts are emailed here")
    role = forms.ChoiceField(choices=Profile.ROLE_CHOICES)
    member_id = forms.CharField(max_length=20, label="USN / Staff ID")
    department = forms.ModelChoiceField(Department.objects.all(), required=False)
    phone = forms.CharField(max_length=15, required=False)
    semester = forms.IntegerField(min_value=1, max_value=10, required=False)
    designation = forms.CharField(max_length=60, required=False)
    password = forms.CharField(widget=forms.PasswordInput, help_text="Member can change it later")

    def clean_member_id(self):
        value = self.cleaned_data["member_id"].strip().upper()
        if Profile.objects.filter(member_id__iexact=value).exists() or User.objects.filter(username=value).exists():
            raise forms.ValidationError("This ID is already registered.")
        return value

    def clean_password(self):
        password = self.cleaned_data["password"]
        validate_password(password)
        return password

    def clean(self):
        data = super().clean()
        if data.get("role") == Profile.STUDENT and not data.get("department"):
            self.add_error("department", "Students need a department.")
        return data

    @transaction.atomic
    def save(self):
        d = self.cleaned_data
        user = User.objects.create_user(
            username=d["member_id"], password=d["password"], email=d.get("email", ""),
            first_name=d["first_name"], last_name=d.get("last_name", ""),
        )
        Profile.objects.create(
            user=user, role=d["role"], member_id=d["member_id"], department=d.get("department"),
            phone=d.get("phone", ""), semester=d.get("semester"), designation=d.get("designation", ""),
        )
        return user


class ContactForm(forms.Form):
    email = forms.EmailField(required=False)
    phone = forms.CharField(max_length=15, required=False)


class PinForm(forms.Form):
    current_password = forms.CharField(widget=forms.PasswordInput, help_text="Your sign-in password, to confirm it is you")
    pin = forms.RegexField(r"^\d{4}$", label="New 4-digit PIN", max_length=4,
                           widget=forms.PasswordInput(attrs={"inputmode": "numeric", "maxlength": 4}),
                           error_messages={"invalid": "The PIN must be exactly 4 digits."})
    pin_again = forms.CharField(label="Type the PIN again", max_length=4,
                                widget=forms.PasswordInput(attrs={"inputmode": "numeric", "maxlength": 4}))

    def __init__(self, user, *args, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_current_password(self):
        if not self.user.check_password(self.cleaned_data["current_password"]):
            raise forms.ValidationError("Wrong password.")
        return self.cleaned_data["current_password"]

    def clean(self):
        data = super().clean()
        if data.get("pin") and data.get("pin") != data.get("pin_again"):
            self.add_error("pin_again", "The two PINs do not match.")
        if data.get("pin") in {"0000", "1111", "1234", "4321", "9999"}:
            self.add_error("pin", "Pick a PIN that is harder to guess.")
        return data
