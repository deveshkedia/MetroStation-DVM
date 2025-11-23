from django.urls import path
from . import views

app_name = 'metro'

urlpatterns = [
    # Passenger URLs
    path('', views.passenger_dashboard, name='passenger_dashboard'),
    path('buy-ticket/', views.buy_ticket, name='buy_ticket'),
    path('tickets/', views.view_tickets, name='view_tickets'),
    path('profile/edit/', views.edit_profile, name='edit_profile'),
    path('wallet/add-money/', views.add_wallet_money, name='add_wallet_money'),
    
    # Scanner URLs
    path('scanner/', views.scanner_dashboard, name='scanner_dashboard'),
    path('scanner/scan/', views.scan_ticket, name='scan_ticket'),
    path('scanner/offline-ticket/', views.create_offline_ticket, name='create_offline_ticket'),
    
    # AJAX URLs
    path('ajax/stations/', views.get_stations, name='get_stations'),
    path('ajax/calculate-price/', views.calculate_ticket_price, name='calculate_ticket_price'),
]
