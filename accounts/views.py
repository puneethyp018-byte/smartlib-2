from django.contrib import messages
from django.contrib.auth import get_user_model, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import PasswordChangeView
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from circulation.services import outstanding_fines
from core.decorators import librarian_required

from .forms import ContactForm, LoginForm, MemberForm, PinForm
from .models import Profile

User = get_user_model()


def login_view(request):
    if request.user.is_authenticated:
        return redirect("core:dashboard")
    role = request.POST.get("role") or request.GET.get("role") or Profile.STUDENT
    form = LoginForm(request, data=request.POST or None, initial={"role": role, "remember": True})
    if request.method == "POST" and form.is_valid():
        login(request, form.user)
        if not form.cleaned_data.get("remember"):
            request.session.set_expiry(0)  # shared computer: end session when the browser closes
        messages.success(request, f"Welcome back, {form.user.profile.display_name.split()[0]}!")
        nxt = request.GET.get("next", "")
        safe = url_has_allowed_host_and_scheme(nxt, {request.get_host()}, request.is_secure())
        return redirect(nxt if nxt and safe else "core:dashboard")
    return render(request, "accounts/login.html", {"form": form, "active_role": role})


@require_POST
def logout_view(request):
    logout(request)
    messages.info(request, "You have been signed out.")
    return redirect("accounts:login")


@login_required
def my_profile(request):
    profile = request.user.profile
    form = ContactForm(request.POST if request.POST.get("form") == "contact" else None,
                       initial={"email": request.user.email, "phone": profile.phone})
    pin_form = PinForm(request.user, request.POST if request.POST.get("form") == "pin" else None)
    if pin_form.is_bound and pin_form.is_valid():
        profile.set_pin(pin_form.cleaned_data["pin"])
        profile.save(update_fields=["kiosk_pin"])
        messages.success(request, "Kiosk PIN saved. Use it after scanning your ID card at the kiosk.")
        return redirect("accounts:profile")
    if form.is_bound and form.is_valid():
        request.user.email = form.cleaned_data["email"]
        request.user.save(update_fields=["email"])
        profile.phone = form.cleaned_data["phone"]
        profile.save(update_fields=["phone"])
        messages.success(request, "Contact details saved.")
        return redirect("accounts:profile")
    return render(request, "accounts/profile.html", {"form": form, "pin_form": pin_form})


class ChangePassword(PasswordChangeView):
    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("accounts:profile")

    def form_valid(self, form):
        messages.success(self.request, "Password changed.")
        return super().form_valid(form)


@librarian_required
def member_list(request):
    q = request.GET.get("q", "").strip()
    role = request.GET.get("role", "")
    members = Profile.objects.select_related("user", "department").annotate(
        open_loans=Count("user__loans", filter=Q(user__loans__returned_on__isnull=True))
    )
    if q:
        members = members.filter(
            Q(member_id__icontains=q) | Q(user__first_name__icontains=q) | Q(user__last_name__icontains=q)
        )
    if role:
        members = members.filter(role=role)
    page = Paginator(members, 15).get_page(request.GET.get("page"))
    everyone = Profile.objects.all()
    summary = {
        "students": everyone.filter(role=Profile.STUDENT).count(),
        "staff": everyone.filter(role=Profile.STAFF).count(),
        "blocked": everyone.filter(user__is_active=False).count(),
        "no_pin": everyone.exclude(role=Profile.LIBRARIAN).filter(kiosk_pin="").count(),
    }
    return render(request, "accounts/member_list.html", {"page": page, "q": q, "role_filter": role,
                                                         "roles": Profile.ROLE_CHOICES, "summary": summary})


@librarian_required
def member_add(request):
    form = MemberForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        messages.success(request, f"{user.profile.display_name} added. They can log in with {user.profile.member_id}.")
        return redirect("accounts:member_detail", pk=user.profile.pk)
    return render(request, "accounts/member_form.html", {"form": form})


@librarian_required
def member_detail(request, pk):
    profile = get_object_or_404(Profile.objects.select_related("user", "department"), pk=pk)
    loans = profile.user.loans.select_related("copy__book")[:30]
    return render(request, "accounts/member_detail.html", {
        "member": profile, "loans": loans, "owed": outstanding_fines(profile.user),
    })


@librarian_required
@require_POST
def member_toggle(request, pk):
    profile = get_object_or_404(Profile, pk=pk)
    if profile.user == request.user:
        messages.error(request, "You cannot block your own account.")
    else:
        profile.user.is_active = not profile.user.is_active
        profile.user.save(update_fields=["is_active"])
        state = "unblocked" if profile.user.is_active else "blocked"
        messages.success(request, f"{profile.display_name} {state}.")
    return redirect("accounts:member_detail", pk=pk)


@librarian_required
@require_POST
def member_reset_pin(request, pk):
    profile = get_object_or_404(Profile, pk=pk)
    profile.kiosk_pin = ""
    profile.save(update_fields=["kiosk_pin"])
    messages.success(request, f"Kiosk PIN cleared. {profile.display_name} must set a new one under My profile.")
    return redirect("accounts:member_detail", pk=pk)
