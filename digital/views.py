from django import forms
from django.contrib import messages
from django.db.models import F, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from core.decorators import any_role_required, librarian_required

from .models import EResource


class EResourceForm(forms.ModelForm):
    class Meta:
        model = EResource
        fields = ["title", "kind", "publisher", "subject", "department", "book", "url", "file",
                  "identifier", "access", "description"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}


@any_role_required
def library(request):
    kind = request.GET.get("kind", "")
    q = request.GET.get("q", "").strip()
    items = EResource.objects.select_related("department", "book")
    if kind:
        items = items.filter(kind=kind)
    if q:
        items = items.filter(Q(title__icontains=q) | Q(subject__icontains=q) | Q(publisher__icontains=q))
    counts = {k: EResource.objects.filter(kind=k).count() for k, _ in EResource.KIND_CHOICES}
    return render(request, "digital/library.html", {
        "items": items, "kind": kind, "q": q, "kinds": EResource.KIND_CHOICES, "counts": counts,
        "total": sum(counts.values()),
    })


@librarian_required
def add(request):
    form = EResourceForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Added to the digital library.")
        return redirect("digital:library")
    return render(request, "digital/form.html", {"form": form})


@any_role_required
@require_POST
def open_resource(request, pk):
    item = get_object_or_404(EResource, pk=pk)
    EResource.objects.filter(pk=pk).update(views=F("views") + 1)
    return redirect(item.file.url if item.file else item.url)
