from django import forms
from django.contrib.auth import get_user_model
from .models import MetroLine, Station, Ticket, Passenger
from decimal import Decimal

User = get_user_model()


class TicketPurchaseForm(forms.Form):
    """Form for passengers to purchase tickets."""
    metro_line = forms.ModelChoiceField(
        queryset=MetroLine.objects.filter(ticket_purchase_enabled=True),
        widget=forms.Select(attrs={'class': 'form-control'}),
        help_text="Select metro line"
    )
    source_station = forms.ModelChoiceField(
        queryset=Station.objects.none(),
        widget=forms.Select(attrs={'class': 'form-control'}),
        help_text="Select source station"
    )
    destination_station = forms.ModelChoiceField(
        queryset=Station.objects.none(),
        widget=forms.Select(attrs={'class': 'form-control'}),
        help_text="Select destination station"
    )

    def __init__(self, *args, **kwargs):
        metro_line_id = kwargs.pop('metro_line_id', None)
        super().__init__(*args, **kwargs)
        
        # Filter stations based on selected metro line
        if metro_line_id:
            stations = Station.objects.filter(metro_line_id=metro_line_id).order_by('order')
            self.fields['source_station'].queryset = stations
            self.fields['destination_station'].queryset = stations
        else:
            # Set queryset based on first metro line or all if none selected
            metro_lines = MetroLine.objects.filter(ticket_purchase_enabled=True)
            if metro_lines.exists():
                stations = Station.objects.filter(metro_line=metro_lines.first()).order_by('order')
                self.fields['source_station'].queryset = stations
                self.fields['destination_station'].queryset = stations

    def clean(self):
        cleaned_data = super().clean()
        source_station = cleaned_data.get('source_station')
        destination_station = cleaned_data.get('destination_station')

        if source_station and destination_station:
            if source_station == destination_station:
                raise forms.ValidationError("Source and destination stations cannot be the same.")
            if source_station.metro_line != destination_station.metro_line:
                raise forms.ValidationError("Source and destination stations must be on the same metro line.")

        return cleaned_data

    def calculate_price(self):
        """Calculate ticket price based on selected stations."""
        source = self.cleaned_data.get('source_station')
        destination = self.cleaned_data.get('destination_station')
        
        if source and destination:
            stations_count = abs(destination.order - source.order) + 1
            return Ticket.calculate_price(stations_count)
        return Decimal('0.00')


class ProfileEditForm(forms.ModelForm):
    """Form for passengers to edit their profile."""
    first_name = forms.CharField(
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control'})
    )
    last_name = forms.CharField(
        max_length=150,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control'})
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs={'class': 'form-control'})
    )

    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'email']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance:
            self.fields['first_name'].initial = self.instance.first_name
            self.fields['last_name'].initial = self.instance.last_name
            self.fields['email'].initial = self.instance.email


class WalletTopUpForm(forms.Form):
    """Form for adding money to wallet."""
    amount = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        min_value=Decimal('0.01'),
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'step': '0.01',
            'min': '0.01',
            'placeholder': 'Enter amount'
        }),
        help_text="Minimum amount: $0.01"
    )


class TicketScanForm(forms.Form):
    """Form for scanning tickets by ticket ID."""
    ticket_id = forms.IntegerField(
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter Ticket ID',
            'autofocus': True
        }),
        help_text="Enter the ticket ID to scan"
    )
    station = forms.ModelChoiceField(
        queryset=Station.objects.all(),
        widget=forms.Select(attrs={'class': 'form-control'}),
        help_text="Select the current station"
    )
    scan_type = forms.ChoiceField(
        choices=[('ENTRY', 'Entry'), ('EXIT', 'Exit')],
        widget=forms.RadioSelect(attrs={'class': 'form-check-input'}),
        initial='ENTRY'
    )

    def clean_ticket_id(self):
        ticket_id = self.cleaned_data.get('ticket_id')
        try:
            ticket = Ticket.objects.get(id=ticket_id)
            return ticket_id
        except Ticket.DoesNotExist:
            raise forms.ValidationError("Ticket with this ID does not exist.")


class OfflineTicketForm(forms.Form):
    """Form for creating offline tickets (for ticket scanners)."""
    passenger = forms.ModelChoiceField(
        queryset=Passenger.objects.all(),
        widget=forms.Select(attrs={'class': 'form-control'}),
        help_text="Select passenger"
    )
    metro_line = forms.ModelChoiceField(
        queryset=MetroLine.objects.filter(ticket_purchase_enabled=True),
        widget=forms.Select(attrs={'class': 'form-control'}),
        help_text="Select metro line"
    )
    source_station = forms.ModelChoiceField(
        queryset=Station.objects.none(),
        widget=forms.Select(attrs={'class': 'form-control'}),
        help_text="Select source station"
    )
    destination_station = forms.ModelChoiceField(
        queryset=Station.objects.none(),
        widget=forms.Select(attrs={'class': 'form-control'}),
        help_text="Select destination station"
    )
    payment_amount = forms.DecimalField(
        max_digits=10,
        decimal_places=2,
        widget=forms.NumberInput(attrs={
            'class': 'form-control',
            'step': '0.01',
            'readonly': True
        }),
        help_text="Amount to be paid (calculated automatically)"
    )

    def __init__(self, *args, **kwargs):
        metro_line_id = kwargs.pop('metro_line_id', None)
        super().__init__(*args, **kwargs)
        
        if metro_line_id:
            stations = Station.objects.filter(metro_line_id=metro_line_id).order_by('order')
            self.fields['source_station'].queryset = stations
            self.fields['destination_station'].queryset = stations

    def clean(self):
        cleaned_data = super().clean()
        source_station = cleaned_data.get('source_station')
        destination_station = cleaned_data.get('destination_station')

        if source_station and destination_station:
            if source_station == destination_station:
                raise forms.ValidationError("Source and destination stations cannot be the same.")
            if source_station.metro_line != destination_station.metro_line:
                raise forms.ValidationError("Source and destination stations must be on the same metro line.")
            
            # Calculate and set price
            stations_count = abs(destination_station.order - source_station.order) + 1
            price = Ticket.calculate_price(stations_count)
            cleaned_data['payment_amount'] = price

        return cleaned_data

