from django.db import models
from django.contrib.auth import get_user_model
from django.core.validators import MinValueValidator
from decimal import Decimal

User = get_user_model()


class MetroLine(models.Model):
    """Represents a metro line. In this phase, there's only one line."""
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    is_service_active = models.BooleanField(
        default=True,
        help_text="Whether the metro service is currently running"
    )
    ticket_purchase_enabled = models.BooleanField(
        default=True,
        help_text="Whether new tickets can be purchased for this line"
    )
    service_start_time = models.TimeField(
        null=True,
        blank=True,
        help_text="Daily service start time"
    )
    service_end_time = models.TimeField(
        null=True,
        blank=True,
        help_text="Daily service end time"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name

    def is_service_running(self):
        """Check if service is currently running based on time and status."""
        if not self.is_service_active:
            return False
        from django.utils import timezone as tz
        now = tz.now().time()
        if self.service_start_time and self.service_end_time:
            if self.service_start_time <= self.service_end_time:
                return self.service_start_time <= now <= self.service_end_time
            else:  # Service spans midnight
                return now >= self.service_start_time or now <= self.service_end_time
        return self.is_service_active


class Station(models.Model):
    """Represents a station on the metro line."""
    metro_line = models.ForeignKey(
        MetroLine,
        on_delete=models.CASCADE,
        related_name='stations'
    )
    name = models.CharField(max_length=255)
    order = models.PositiveIntegerField(
        help_text="Order/position of station on the line (1, 2, 3, ...)"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['metro_line', 'order']
        unique_together = [['metro_line', 'order'], ['metro_line', 'name']]

    def __str__(self):
        return f"{self.metro_line.name} - {self.name} (Order: {self.order})"


class Passenger(models.Model):
    """Extends User with wallet functionality for purchasing tickets."""
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='passenger'
    )
    wallet_balance = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
        help_text="Current wallet balance in currency units"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.user.username} - Balance: {self.wallet_balance}"

    def add_to_wallet(self, amount):
        """Add money to wallet and create a transaction record."""
        if amount <= 0:
            raise ValueError("Amount must be positive")
        self.wallet_balance += Decimal(str(amount))
        self.save(update_fields=['wallet_balance'])
        WalletTransaction.objects.create(
            passenger=self,
            amount=amount,
            transaction_type=WalletTransaction.TransactionType.DEPOSIT
        )
        return self.wallet_balance

    def deduct_from_wallet(self, amount):
        """Deduct money from wallet."""
        if amount > self.wallet_balance:
            raise ValueError("Insufficient wallet balance")
        if amount <= 0:
            raise ValueError("Amount must be positive")
        self.wallet_balance -= Decimal(str(amount))
        self.save(update_fields=['wallet_balance'])
        WalletTransaction.objects.create(
            passenger=self,
            amount=amount,
            transaction_type=WalletTransaction.TransactionType.PURCHASE
        )
        return self.wallet_balance


class Ticket(models.Model):
    """Represents a ticket purchased by a passenger."""
    
    class TicketStatus(models.TextChoices):
        ACTIVE = 'ACTIVE', 'Active'
        IN_USE = 'IN_USE', 'In use'
        USED = 'USED', 'Used'
        EXPIRED = 'EXPIRED', 'Expired'

    passenger = models.ForeignKey(
        Passenger,
        on_delete=models.CASCADE,
        related_name='tickets'
    )
    source_station = models.ForeignKey(
        Station,
        on_delete=models.PROTECT,
        related_name='tickets_from'
    )
    destination_station = models.ForeignKey(
        Station,
        on_delete=models.PROTECT,
        related_name='tickets_to'
    )
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00'))],
        help_text="Price paid for this ticket"
    )
    stations_traveled = models.PositiveIntegerField(
        help_text="Number of stations traveled (including destination)"
    )
    purchase_date = models.DateTimeField(auto_now_add=True)
    status = models.CharField(
        max_length=10,
        choices=TicketStatus.choices,
        default=TicketStatus.ACTIVE,
        help_text="Current status of the ticket"
    )
    is_used = models.BooleanField(
        default=False,
        help_text="Whether the ticket has been used (deprecated, use status instead)"
    )
    entry_scan_time = models.DateTimeField(
        null=True,
        blank=True,
        help_text="When the ticket was scanned at entry"
    )
    exit_scan_time = models.DateTimeField(
        null=True,
        blank=True,
        help_text="When the ticket was scanned at exit"
    )
    entry_station = models.ForeignKey(
        Station,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='entry_scans',
        help_text="Station where ticket was scanned for entry"
    )
    exit_station = models.ForeignKey(
        Station,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='exit_scans',
        help_text="Station where ticket was scanned for exit"
    )
    is_offline_purchase = models.BooleanField(
        default=False,
        help_text="Whether this ticket was purchased offline at the station"
    )
    valid_until = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Ticket validity expiration time"
    )

    class Meta:
        ordering = ['-purchase_date']

    def __str__(self):
        return f"Ticket #{self.id} - {self.passenger.user.username} ({self.source_station.name} → {self.destination_station.name})"

    def save(self, *args, **kwargs):
        """Calculate stations traveled before saving if not set."""
        if not self.stations_traveled:
            self.stations_traveled = abs(
                self.destination_station.order - self.source_station.order
            ) + 1
        
        # Set is_used based on status for backward compatibility
        if self.status in [self.TicketStatus.USED, self.TicketStatus.EXPIRED]:
            self.is_used = True
        
        super().save(*args, **kwargs)

    def get_status_display_class(self):
        """Get Bootstrap class for status display."""
        status_classes = {
            'ACTIVE': 'success',
            'IN_USE': 'warning',
            'USED': 'secondary',
            'EXPIRED': 'danger'
        }
        return status_classes.get(self.status, 'secondary')

    @staticmethod
    def calculate_price(stations_count, base_price=Decimal('5.00'), price_per_station=Decimal('2.00')):
        """
        Calculate ticket price based on number of stations.
        Default pricing: base_price + (stations_count - 1) * price_per_station
        """
        if stations_count < 1:
            return Decimal('0.00')
        return base_price + (stations_count - 1) * price_per_station


class WalletTransaction(models.Model):
    """Tracks all wallet transactions (deposits and purchases)."""
    
    class TransactionType(models.TextChoices):
        DEPOSIT = 'DEPOSIT', 'Deposit'
        PURCHASE = 'PURCHASE', 'Purchase'

    passenger = models.ForeignKey(
        Passenger,
        on_delete=models.CASCADE,
        related_name='wallet_transactions'
    )
    amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))]
    )
    transaction_type = models.CharField(
        max_length=10,
        choices=TransactionType.choices
    )
    ticket = models.ForeignKey(
        Ticket,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='transactions',
        help_text="Associated ticket if this is a purchase transaction"
    )
    timestamp = models.DateTimeField(auto_now_add=True)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ['-timestamp']

    def __str__(self):
        return f"{self.transaction_type} - {self.amount} - {self.passenger.user.username}"


class FootfallTracking(models.Model):
    """Tracks daily footfall (entry and exit) at each metro station."""
    station = models.ForeignKey(
        Station,
        on_delete=models.CASCADE,
        related_name='footfall_records'
    )
    date = models.DateField(
        help_text="Date of the footfall record"
    )
    entry_count = models.PositiveIntegerField(
        default=0,
        help_text="Number of passengers entering at this station"
    )
    exit_count = models.PositiveIntegerField(
        default=0,
        help_text="Number of passengers exiting at this station"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date', 'station']
        unique_together = [['station', 'date']]
        verbose_name_plural = "Footfall Tracking Records"

    def __str__(self):
        return f"{self.station.name} - {self.date} (Entry: {self.entry_count}, Exit: {self.exit_count})"

    @property
    def total_footfall(self):
        """Total footfall (entry + exit) for the day."""
        return self.entry_count + self.exit_count

    @classmethod
    def increment_entry(cls, station, date=None):
        """Increment entry count for a station on a given date."""
        from django.utils import timezone
        if date is None:
            date = timezone.now().date()
        
        footfall, created = cls.objects.get_or_create(
            station=station,
            date=date,
            defaults={'entry_count': 1}
        )
        if not created:
            footfall.entry_count += 1
            footfall.save(update_fields=['entry_count'])
        return footfall

    @classmethod
    def increment_exit(cls, station, date=None):
        """Increment exit count for a station on a given date."""
        from django.utils import timezone
        if date is None:
            date = timezone.now().date()
        
        footfall, created = cls.objects.get_or_create(
            station=station,
            date=date,
            defaults={'exit_count': 1}
        )
        if not created:
            footfall.exit_count += 1
            footfall.save(update_fields=['exit_count'])
        return footfall
