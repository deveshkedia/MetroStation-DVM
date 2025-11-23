from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from django.db import transaction
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from django.utils import timezone
from django.utils.dateparse import parse_date

from .models import (
    MetroLine, Station, Ticket, Passenger, WalletTransaction, FootfallTracking
)
from .forms import (
    TicketPurchaseForm, ProfileEditForm, WalletTopUpForm,
    TicketScanForm, OfflineTicketForm
)


def is_scanner(user):
    """Check if user has scanner permissions (staff or specific group)."""
    if not user.is_authenticated:
        return False
    print(user.groups.filter(name="Ticket Scanners").exists())
    return user.is_staff or user.groups.filter(name='Ticket Scanners').exists()


def get_or_create_passenger(user):
    """Get or create passenger profile for user."""
    passenger, created = Passenger.objects.get_or_create(user=user)
    return passenger


# Passenger Views
@login_required
def passenger_dashboard(request):
    """Dashboard for passengers to view tickets and wallet balance."""
    try:
        passenger = get_or_create_passenger(request.user)
        tickets = Ticket.objects.filter(passenger=passenger).order_by('-purchase_date')[:10]
        
        context = {
            'passenger': passenger,
            'recent_tickets': tickets,
            'total_tickets': passenger.tickets.count(),
            'active_tickets': passenger.tickets.filter(status__in=[Ticket.TicketStatus.ACTIVE, Ticket.TicketStatus.IN_USE]).count(),
        }
        return render(request, 'metro/passenger/dashboard.html', context)
    except Exception as e:
        messages.error(request, f"Error loading dashboard: {str(e)}")
        return redirect('login')


@login_required
def buy_ticket(request):
    """View for passengers to buy tickets."""
    passenger = get_or_create_passenger(request.user)
    
    # Check if any metro lines exist
    all_metro_lines = MetroLine.objects.all()
    if not all_metro_lines.exists():
        if request.user.is_staff:
            messages.warning(request, "No metro lines are configured. Please add a metro line and stations via the admin panel.")
        else:
            messages.warning(request, "No metro lines are configured. Please contact an administrator to add metro lines.")
        return redirect('metro:passenger_dashboard')
    
    # Get metro lines with ticket purchase enabled
    metro_lines = MetroLine.objects.filter(ticket_purchase_enabled=True)
    
    # If no lines have ticket purchase enabled, auto-enable it for all lines
    if not metro_lines.exists():
        all_metro_lines.update(ticket_purchase_enabled=True)
        metro_lines = MetroLine.objects.filter(ticket_purchase_enabled=True)
        messages.info(request, "Ticket purchase has been automatically enabled for all metro lines.")
    
    # Get default metro line or first available
    selected_metro_line = None
    stations = Station.objects.none()
    
    # Check if metro_line is specified in query params
    metro_line_id_param = request.GET.get('metro_line')
    if metro_line_id_param:
        try:
            selected_metro_line = MetroLine.objects.get(id=metro_line_id_param, ticket_purchase_enabled=True)
        except MetroLine.DoesNotExist:
            selected_metro_line = None
    
    if not selected_metro_line and metro_lines.exists():
        selected_metro_line = metro_lines.first()
    
    if selected_metro_line:
        stations = Station.objects.filter(metro_line=selected_metro_line).order_by('order')
    
    if request.method == 'POST':
        form = TicketPurchaseForm(request.POST)
        metro_line_id = request.POST.get('metro_line')
        
        if metro_line_id:
            selected_metro_line = MetroLine.objects.get(id=metro_line_id)
            stations = Station.objects.filter(metro_line_id=metro_line_id).order_by('order')
            form.fields['source_station'].queryset = stations
            form.fields['destination_station'].queryset = stations
        
        if form.is_valid():
            source_station = form.cleaned_data['source_station']
            destination_station = form.cleaned_data['destination_station']
            
            # Calculate price
            stations_count = abs(destination_station.order - source_station.order) + 1
            price = Ticket.calculate_price(stations_count)
            
            # Check wallet balance
            if passenger.wallet_balance < price:
                messages.error(request, f"Insufficient wallet balance. Required: ${price}, Available: ${passenger.wallet_balance}")
                context = {
                    'form': form,
                    'metro_lines': metro_lines,
                    'passenger': passenger,
                    'selected_metro_line': selected_metro_line,
                    'stations': stations,
                }
                return render(request, 'metro/passenger/buy_ticket.html', context)
            
            # Create ticket
            try:
                with transaction.atomic():
                    ticket = Ticket.objects.create(
                        passenger=passenger,
                        source_station=source_station,
                        destination_station=destination_station,
                        price=price,
                        stations_traveled=stations_count,
                        status=Ticket.TicketStatus.ACTIVE
                    )
                    passenger.deduct_from_wallet(price)
                    WalletTransaction.objects.filter(
                        passenger=passenger,
                        transaction_type=WalletTransaction.TransactionType.PURCHASE
                    ).latest('timestamp').ticket = ticket
                    WalletTransaction.objects.filter(
                        passenger=passenger,
                        transaction_type=WalletTransaction.TransactionType.PURCHASE
                    ).latest('timestamp').save()
                
                messages.success(request, f"Ticket purchased successfully! Ticket ID: {ticket.id}")
                return redirect('metro:view_tickets')
            except Exception as e:
                messages.error(request, f"Error purchasing ticket: {str(e)}")
    else:
        form = TicketPurchaseForm()
        if selected_metro_line:
            form.fields['metro_line'].initial = selected_metro_line.id
            form.fields['source_station'].queryset = stations
            form.fields['destination_station'].queryset = stations
    
    # Get all stations for all metro lines for network visualization
    all_stations_by_line = {}
    shared_stations = {}
    
    for line in metro_lines:
        line_stations = list(Station.objects.filter(metro_line=line).order_by('order'))
        all_stations_by_line[line.id] = line_stations
        
        # Find shared stations (stations with same name on multiple lines)
        for station in line_stations:
            station_name = station.name
            if station_name not in shared_stations:
                shared_stations[station_name] = []
            shared_stations[station_name].append({
                'line_id': line.id,
                'line_name': line.name,
                'station': station
            })
    
    # Filter to only stations that appear on multiple lines
    shared_stations = {k: v for k, v in shared_stations.items() if len(v) > 1}
    
    context = {
        'form': form,
        'metro_lines': metro_lines,
        'passenger': passenger,
        'selected_metro_line': selected_metro_line,
        'stations': stations,
        'all_stations_by_line': all_stations_by_line,
        'shared_stations': shared_stations,
    }
    return render(request, 'metro/passenger/buy_ticket.html', context)


@login_required
def view_tickets(request):
    """View all tickets for the logged-in passenger."""
    passenger = get_or_create_passenger(request.user)
    tickets = Ticket.objects.filter(passenger=passenger).order_by('-purchase_date')
    
    # Filter by status if provided
    status_filter = request.GET.get('status')
    if status_filter:
        tickets = tickets.filter(status=status_filter)
    
    context = {
        'tickets': tickets,
        'passenger': passenger,
        'status_filter': status_filter,
    }
    return render(request, 'metro/passenger/view_tickets.html', context)


@login_required
def edit_profile(request):
    """View for passengers to edit their profile."""
    passenger = get_or_create_passenger(request.user)
    
    if request.method == 'POST':
        form = ProfileEditForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Profile updated successfully!")
            return redirect('metro:passenger_dashboard')
    else:
        form = ProfileEditForm(instance=request.user)
    
    context = {
        'form': form,
        'passenger': passenger,
    }
    return render(request, 'metro/passenger/edit_profile.html', context)


@login_required
def add_wallet_money(request):
    """View for passengers to add money to their wallet."""
    passenger = get_or_create_passenger(request.user)
    
    if request.method == 'POST':
        form = WalletTopUpForm(request.POST)
        if form.is_valid():
            amount = form.cleaned_data['amount']
            try:
                passenger.add_to_wallet(amount)
                messages.success(request, f"${amount} added to wallet successfully!")
                return redirect('metro:passenger_dashboard')
            except Exception as e:
                messages.error(request, f"Error adding money: {str(e)}")
    else:
        form = WalletTopUpForm()
    
    context = {
        'form': form,
        'passenger': passenger,
    }
    return render(request, 'metro/passenger/add_wallet_money.html', context)


# Scanner Views
@login_required
@user_passes_test(is_scanner)
def scanner_dashboard(request):
    """Dashboard for ticket scanners."""
    today = timezone.now().date()
    today_footfall = FootfallTracking.objects.filter(date=today)
    total_entry = sum(f.entry_count for f in today_footfall)
    total_exit = sum(f.exit_count for f in today_footfall)
    
    context = {
        'today_entry': total_entry,
        'today_exit': total_exit,
        'stations': Station.objects.all(),
    }
    return render(request, 'metro/scanner/dashboard.html', context)


@login_required
@user_passes_test(is_scanner)
def scan_ticket(request):
    """View for scanning tickets by ticket ID."""
    if request.method == 'POST':
        form = TicketScanForm(request.POST)
        if form.is_valid():
            ticket_id = form.cleaned_data['ticket_id']
            station = form.cleaned_data['station']
            scan_type = form.cleaned_data['scan_type']
            
            try:
                ticket = Ticket.objects.get(id=ticket_id)
                
                # Check ticket status
                if ticket.status == Ticket.TicketStatus.USED:
                    messages.error(request, "This ticket has already been used.")
                    return render(request, 'metro/scanner/scan_ticket.html', {'form': form})
                
                if ticket.status == Ticket.TicketStatus.EXPIRED:
                    messages.error(request, "This ticket has expired.")
                    return render(request, 'metro/scanner/scan_ticket.html', {'form': form})
                
                # Process entry scan
                if scan_type == 'ENTRY':
                    if ticket.entry_scan_time:
                        messages.warning(request, "Ticket already scanned for entry.")
                        return render(request, 'metro/scanner/scan_ticket.html', {'form': form})
                    
                    ticket.entry_station = station
                    ticket.entry_scan_time = timezone.now()
                    ticket.status = Ticket.TicketStatus.IN_USE
                    ticket.save()
                    
                    # Track footfall
                    FootfallTracking.increment_entry(station)
                    
                    messages.success(request, f"Entry scan successful! Ticket ID: {ticket.id}")
                
                # Process exit scan
                elif scan_type == 'EXIT':
                    if not ticket.entry_scan_time:
                        messages.error(request, "Ticket not scanned for entry. Please scan entry first.")
                        return render(request, 'metro/scanner/scan_ticket.html', {'form': form})
                    
                    if ticket.exit_scan_time:
                        messages.warning(request, "Ticket already scanned for exit.")
                        return render(request, 'metro/scanner/scan_ticket.html', {'form': form})
                    
                    ticket.exit_station = station
                    ticket.exit_scan_time = timezone.now()
                    ticket.status = Ticket.TicketStatus.USED
                    ticket.save()
                    
                    # Track footfall
                    FootfallTracking.increment_exit(station)
                    
                    messages.success(request, f"Exit scan successful! Ticket ID: {ticket.id}")
                
                return redirect('metro:scanner_dashboard')
                
            except Ticket.DoesNotExist:
                messages.error(request, "Ticket not found.")
    else:
        form = TicketScanForm()
    
    return render(request, 'metro/scanner/scan_ticket.html', {'form': form})


@login_required
@user_passes_test(is_scanner)
def create_offline_ticket(request):
    """View for creating offline tickets (for passengers paying at station)."""
    metro_lines = MetroLine.objects.filter(ticket_purchase_enabled=True)
    
    if request.method == 'POST':
        form = OfflineTicketForm(request.POST)
        metro_line_id = request.POST.get('metro_line')
        
        if metro_line_id:
            stations = Station.objects.filter(metro_line_id=metro_line_id).order_by('order')
            form.fields['source_station'].queryset = stations
            form.fields['destination_station'].queryset = stations
        
        if form.is_valid():
            passenger = form.cleaned_data['passenger']
            source_station = form.cleaned_data['source_station']
            destination_station = form.cleaned_data['destination_station']
            price = form.cleaned_data['payment_amount']
            
            # Calculate stations count
            stations_count = abs(destination_station.order - source_station.order) + 1
            
            # Create ticket as used (offline purchase, marked as used immediately)
            try:
                with transaction.atomic():
                    ticket = Ticket.objects.create(
                        passenger=passenger,
                        source_station=source_station,
                        destination_station=destination_station,
                        price=price,
                        stations_traveled=stations_count,
                        status=Ticket.TicketStatus.USED,
                        is_offline_purchase=True,
                        is_used=True,
                        entry_scan_time=timezone.now(),
                        entry_station=source_station,
                        exit_scan_time=timezone.now(),
                        exit_station=destination_station,
                    )
                    
                    # Track footfall
                    FootfallTracking.increment_entry(source_station)
                    FootfallTracking.increment_exit(destination_station)
                
                messages.success(request, f"Offline ticket created successfully! Ticket ID: {ticket.id}")
                return redirect('metro:scanner_dashboard')
            except Exception as e:
                messages.error(request, f"Error creating ticket: {str(e)}")
    else:
        form = OfflineTicketForm()
    
    context = {
        'form': form,
        'metro_lines': metro_lines,
    }
    return render(request, 'metro/scanner/create_offline_ticket.html', context)


# AJAX views for dynamic form updates
@login_required
def get_stations(request):
    """AJAX view to get stations for a metro line."""
    metro_line_id = request.GET.get('metro_line_id')
    if metro_line_id:
        stations = Station.objects.filter(metro_line_id=metro_line_id).order_by('order')
        stations_data = [{'id': s.id, 'name': s.name} for s in stations]
        return JsonResponse({'stations': stations_data})
    return JsonResponse({'stations': []})


@login_required
@user_passes_test(is_scanner)
def calculate_ticket_price(request):
    """AJAX view to calculate ticket price."""
    source_id = request.GET.get('source_station_id')
    destination_id = request.GET.get('destination_station_id')
    
    if source_id and destination_id:
        try:
            source = Station.objects.get(id=source_id)
            destination = Station.objects.get(id=destination_id)
            stations_count = abs(destination.order - source.order) + 1
            price = Ticket.calculate_price(stations_count)
            return JsonResponse({'price': str(price), 'stations_count': stations_count})
        except Station.DoesNotExist:
            return JsonResponse({'error': 'Station not found'}, status=400)
    
    return JsonResponse({'error': 'Invalid request'}, status=400)
