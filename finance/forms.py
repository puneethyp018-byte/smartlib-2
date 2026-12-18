from django import forms

from catalogue.models import Book, Currency

from .models import Expense, FinancialYear


class DateInput(forms.DateInput):
    input_type = "date"


class FinancialYearForm(forms.ModelForm):
    class Meta:
        model = FinancialYear
        fields = ["name", "start_date", "end_date", "budget"]
        widgets = {"start_date": DateInput(), "end_date": DateInput()}
        help_texts = {"name": "e.g. 2026-27 (1 April to 31 March)"}


class PurchaseForm(forms.Form):
    date = forms.DateField(widget=DateInput())
    vendor = forms.CharField(max_length=120)
    invoice_no = forms.CharField(max_length=40)
    book = forms.ModelChoiceField(Book.objects.order_by("title"))
    quantity = forms.IntegerField(min_value=1, max_value=200)
    currency = forms.ModelChoiceField(Currency.objects.all())
    unit_price = forms.DecimalField(max_digits=10, decimal_places=2, min_value=0,
                                    help_text="Price of one book in the chosen currency")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["currency"].initial = Currency.objects.filter(code="INR").first()


class ExpenseForm(forms.ModelForm):
    class Meta:
        model = Expense
        fields = ["date", "title", "category", "amount_inr"]
        widgets = {"date": DateInput()}
        labels = {"amount_inr": "Amount (Rs.)"}
