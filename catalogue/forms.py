from django import forms

from .models import Book, BookCopy, BookRequest, Currency, Recommendation


class BookForm(forms.ModelForm):
    class Meta:
        model = Book
        fields = [
            "title", "author", "publisher", "isbn", "edition", "volume", "year", "section",
            "department", "subject", "exam", "shelf", "currency", "price_original", "cover", "description",
        ]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance.pk:
            self.fields["currency"].initial = Currency.objects.filter(code="INR").first()
        self.fields["currency"].help_text = "Imported book? Pick its currency. Price is converted to Rupees automatically."


class CopyAddForm(forms.Form):
    count = forms.IntegerField(min_value=1, max_value=50, initial=1, label="How many copies")
    tags = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={"rows": 3, "placeholder": "Scan RFID labels here, one per line (optional)"}),
        help_text="Leave empty to generate RFID tag numbers automatically.",
    )

    def clean(self):
        data = super().clean()
        tags = [t.strip().upper() for t in (data.get("tags") or "").splitlines() if t.strip()]
        if tags and len(tags) != data.get("count"):
            raise forms.ValidationError(f"You scanned {len(tags)} tags but asked for {data.get('count')} copies.")
        if len(set(tags)) != len(tags):
            raise forms.ValidationError("The same tag is scanned twice.")
        taken = BookCopy.objects.filter(rfid_tag__in=tags).values_list("rfid_tag", flat=True)
        if taken:
            raise forms.ValidationError(f"Already used: {', '.join(taken)}")
        data["tag_list"] = tags
        return data


class RecommendationForm(forms.ModelForm):
    class Meta:
        model = Recommendation
        fields = ["subject", "note"]
        widgets = {"note": forms.TextInput(attrs={"placeholder": "Why students should read it"})}


class BookRequestForm(forms.ModelForm):
    class Meta:
        model = BookRequest
        fields = ["title", "author", "edition", "copies", "reason"]


class CurrencyForm(forms.ModelForm):
    class Meta:
        model = Currency
        fields = ["code", "name", "symbol", "rate_to_inr"]
