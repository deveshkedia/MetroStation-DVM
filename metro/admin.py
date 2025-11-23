from django.contrib import admin
from django.utils.html import format_html
from django.urls import reverse
from django.utils import timezone
from .models import MetroLine, Station, Passenger, Ticket, WalletTransaction, FootfallTracking


@admin.register(MetroLine)
class MetroLineAdmin(admin.ModelAdmin):
    list_display = ['name', 'service_status', 'ticket_purchase_status', 'service_hours', 'created_at']
    list_filter = ['is_service_active', 'ticket_purchase_enabled']
    search_fields = ['name', 'description']
    readonly_fields = ['created_at', 'updated_at', 'service_status']
    fieldsets = (
        ('Basic Information', {
            'fields': ('name', 'description')
        }),
        ('Service Control', {
            'fields': ('is_service_active', 'ticket_purchase_enabled', 'service_start_time', 'service_end_time')
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )

    def service_status(self, obj):
        if obj.is_service_active:
            return format_html('<span style="color: green;">●</span> Active')
        return format_html('<span style="color: red;">●</span> Inactive')
    service_status.short_description = 'Service Status'

    def ticket_purchase_status(self, obj):
        if obj.ticket_purchase_enabled:
            return format_html('<span style="color: green;">●</span> Enabled')
        return format_html('<span style="color: red;">●</span> Disabled')
    ticket_purchase_status.short_description = 'Ticket Purchase'

    def service_hours(self, obj):
        if obj.service_start_time and obj.service_end_time:
            return f"{obj.service_start_time.strftime('%H:%M')} - {obj.service_end_time.strftime('%H:%M')}"
        return "Not set"
    service_hours.short_description = 'Service Hours'


@admin.register(Station)
class StationAdmin(admin.ModelAdmin):
    list_display = ['name', 'metro_line', 'order', 'created_at']
    list_filter = ['metro_line', 'created_at']
    search_fields = ['name', 'metro_line__name']
    ordering = ['metro_line', 'order']
    readonly_fields = ['created_at']
    fieldsets = (
        ('Station Information', {
            'fields': ('metro_line', 'name', 'order')
        }),
        ('Timestamps', {
            'fields': ('created_at',),
            'classes': ('collapse',)
        }),
    )

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        # Make it easy for admins to add stations
        form.base_fields['metro_line'].help_text = 'Select the metro line for this station'
        form.base_fields['order'].help_text = 'Enter the order/position of this station (1, 2, 3, ...)'
        return form


@admin.register(Passenger)
class PassengerAdmin(admin.ModelAdmin):
    list_display = ['user', 'wallet_balance', 'ticket_count', 'created_at', 'updated_at']
    list_filter = ['created_at', 'updated_at']
    search_fields = ['user__username', 'user__email']
    readonly_fields = ['created_at', 'updated_at', 'ticket_count']
    fieldsets = (
        ('User Information', {
            'fields': ('user',)
        }),
        ('Wallet Information', {
            'fields': ('wallet_balance', 'ticket_count')
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )

    def ticket_count(self, obj):
        return obj.tickets.count()
    ticket_count.short_description = 'Total Tickets'


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = [
        'id', 'passenger', 'source_station', 'destination_station',
        'stations_traveled', 'price', 'status_display', 'is_offline_purchase', 'purchase_date'
    ]
    list_filter = ['status', 'is_used', 'is_offline_purchase', 'purchase_date', 'source_station__metro_line']
    search_fields = [
        'id',
        'passenger__user__username',
        'source_station__name',
        'destination_station__name'
    ]
    readonly_fields = ['purchase_date', 'stations_traveled', 'entry_scan_time', 'exit_scan_time']
    date_hierarchy = 'purchase_date'
    fieldsets = (
        ('Passenger Information', {
            'fields': ('passenger',)
        }),
        ('Route Information', {
            'fields': ('source_station', 'destination_station', 'stations_traveled')
        }),
        ('Ticket Details', {
            'fields': ('price', 'status', 'is_used', 'is_offline_purchase', 'purchase_date', 'valid_until')
        }),
        ('Scanning Information', {
            'fields': ('entry_station', 'entry_scan_time', 'exit_station', 'exit_scan_time'),
            'classes': ('collapse',)
        }),
    )

    def status_display(self, obj):
        colors = {
            'ACTIVE': 'green',
            'IN_USE': 'orange',
            'USED': 'gray',
            'EXPIRED': 'red'
        }
        color = colors.get(obj.status, 'gray')
        return format_html('<span style="color: {};">●</span> {}', color, obj.get_status_display())
    status_display.short_description = 'Status'


@admin.register(WalletTransaction)
class WalletTransactionAdmin(admin.ModelAdmin):
    list_display = [
        'id', 'passenger', 'transaction_type', 'amount',
        'ticket', 'timestamp', 'description'
    ]
    list_filter = ['transaction_type', 'timestamp']
    search_fields = [
        'passenger__user__username',
        'description'
    ]
    readonly_fields = ['timestamp']
    date_hierarchy = 'timestamp'
    fieldsets = (
        ('Transaction Information', {
            'fields': ('passenger', 'transaction_type', 'amount', 'ticket')
        }),
        ('Details', {
            'fields': ('description', 'timestamp')
        }),
    )


@admin.register(FootfallTracking)
class FootfallTrackingAdmin(admin.ModelAdmin):
    list_display = ['station', 'date', 'entry_count', 'exit_count', 'total_footfall_display', 'metro_line']
    list_filter = ['date', 'station__metro_line']
    search_fields = ['station__name']
    readonly_fields = ['created_at', 'updated_at', 'total_footfall_display']
    date_hierarchy = 'date'
    ordering = ['-date', 'station']
    
    fieldsets = (
        ('Station Information', {
            'fields': ('station', 'date')
        }),
        ('Footfall Statistics', {
            'fields': ('entry_count', 'exit_count', 'total_footfall_display')
        }),
        ('Timestamps', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )

    def metro_line(self, obj):
        return obj.station.metro_line.name
    metro_line.short_description = 'Metro Line'

    def total_footfall_display(self, obj):
        return obj.total_footfall
    total_footfall_display.short_description = 'Total Footfall'

    def changelist_view(self, request, extra_context=None):
        extra_context = extra_context or {}
        # Add today's footfall summary
        today = timezone.now().date()
        today_footfall = FootfallTracking.objects.filter(date=today)
        extra_context['today_total_entry'] = sum(f.entry_count for f in today_footfall)
        extra_context['today_total_exit'] = sum(f.exit_count for f in today_footfall)
        return super().changelist_view(request, extra_context=extra_context)
