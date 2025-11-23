"""
Django management command to seed the database with default metro lines and stations.

Usage:
    python manage.py seed_metro
    python manage.py seed_metro --clear (to clear existing data first)
"""

from django.core.management.base import BaseCommand
from metro.models import MetroLine, Station, Ticket, FootfallTracking


class Command(BaseCommand):
    help = 'Seed the database with default metro lines and stations'

    def add_arguments(self, parser):
        parser.add_argument(
            '--clear',
            action='store_true',
            help='Clear existing metro lines and stations before seeding',
        )

    def handle(self, *args, **options):
        if options['clear']:
            self.stdout.write(self.style.WARNING('Clearing existing metro data...'))
            # Delete in order to respect foreign key constraints
            FootfallTracking.objects.all().delete()
            Ticket.objects.all().delete()
            Station.objects.all().delete()
            MetroLine.objects.all().delete()
            self.stdout.write(self.style.SUCCESS('✓ Cleared existing metro data'))

        # Define metro lines with their stations
        metro_lines_data = [
            {
                'name': 'Main Metro Line',
                'description': 'The primary north-south metro line connecting Central Station to Suburban Hub',
                'stations': [
                    ("Central Station", 1),
                    ("Downtown Plaza", 2),
                    ("City Park", 3),
                    ("University Campus", 4),
                    ("Business District", 5),
                    ("Airport Terminal", 6),
                    ("Shopping Mall", 7),
                    ("Residential Area", 8),
                    ("Industrial Zone", 9),
                    ("Suburban Hub", 10),
                ]
            },
            {
                'name': 'East-West Express',
                'description': 'Fast east-west connection linking residential areas with business districts',
                'stations': [
                    ("Riverside Park", 1),
                    ("Tech Hub", 2),
                    ("Central Station", 3),
                    ("Sports Complex", 4),
                    ("Medical Center", 5),
                    ("Entertainment District", 6),
                    ("Harbor Front", 7),
                    ("Coastal Village", 8),
                ]
            },
            {
                'name': 'Circle Line',
                'description': 'Circular route connecting all major districts around the city center',
                'stations': [
                    ("Grand Central", 1),
                    ("Financial District", 2),
                    ("Business District", 3),
                    ("Tech Hub", 4),
                    ("University Campus", 5),
                    ("Cultural Quarter", 6),
                    ("Museum District", 7),
                    ("Art Gallery", 8),
                    ("Theater Square", 9),
                    ("Convention Center", 10),
                ]
            },
            {
                'name': 'Airport Express',
                'description': 'Direct high-speed connection from city center to airport',
                'stations': [
                    ("Central Station", 1),
                    ("Business District", 2),
                    ("Airport Terminal", 3),
                ]
            },
            {
                'name': 'University Line',
                'description': 'Connecting university campuses with student areas and city center',
                'stations': [
                    ("University Campus", 1),
                    ("Student Village", 2),
                    ("Library Square", 3),
                    ("Research Park", 4),
                    ("Sports Complex", 5),
                    ("City Park", 6),
                    ("Central Station", 7),
                ]
            },
        ]

        total_created_lines = 0
        total_created_stations = 0
        total_updated_stations = 0

        for line_data in metro_lines_data:
            # Create or get metro line
            self.stdout.write(f'\n{"="*60}')
            self.stdout.write(f'Processing: {line_data["name"]}')
            self.stdout.write(f'{"="*60}')
            
            metro_line, created = MetroLine.objects.get_or_create(
                name=line_data['name'],
                defaults={
                    'description': line_data['description'],
                    'is_service_active': True,
                    'ticket_purchase_enabled': True
                }
            )
            
            if created:
                total_created_lines += 1
                self.stdout.write(self.style.SUCCESS(f'✓ Created metro line: {metro_line.name}'))
            else:
                self.stdout.write(self.style.WARNING(f'→ Metro line already exists: {metro_line.name}'))
                # Ensure it's enabled
                metro_line.ticket_purchase_enabled = True
                metro_line.is_service_active = True
                if not metro_line.description:
                    metro_line.description = line_data['description']
                metro_line.save()
                self.stdout.write(self.style.SUCCESS('✓ Updated metro line settings'))

            # Create stations for this line
            self.stdout.write(f'\nCreating stations for {metro_line.name}...')
            created_count = 0
            updated_count = 0
            
            for station_name, order in line_data['stations']:
                station, created = Station.objects.get_or_create(
                    metro_line=metro_line,
                    name=station_name,
                    defaults={'order': order}
                )
                
                if created:
                    created_count += 1
                    total_created_stations += 1
                    self.stdout.write(self.style.SUCCESS(f'  ✓ Created: {station_name} (Order: {order})'))
                else:
                    # Update order if it changed
                    if station.order != order:
                        station.order = order
                        station.save()
                        updated_count += 1
                        total_updated_stations += 1
                        self.stdout.write(self.style.WARNING(f'  → Updated: {station_name} (Order: {order})'))
                    else:
                        self.stdout.write(self.style.SUCCESS(f'  → Exists: {station_name} (Order: {order})'))

            # Show stations for this line
            self.stdout.write(f'\n{metro_line.name} Stations:')
            for station in metro_line.stations.all().order_by('order'):
                self.stdout.write(f'  {station.order:2d}. {station.name}')
            
            if created_count > 0:
                self.stdout.write(self.style.SUCCESS(f'  Created {created_count} new station(s)'))
            if updated_count > 0:
                self.stdout.write(self.style.WARNING(f'  Updated {updated_count} station(s)'))

        # Final Summary
        self.stdout.write(f'\n{"="*60}')
        self.stdout.write(self.style.SUCCESS('✓ METRO SYSTEM SEEDED SUCCESSFULLY!'))
        self.stdout.write(f'{"="*60}')
        
        all_lines = MetroLine.objects.all()
        self.stdout.write(f'\nTotal Metro Lines: {all_lines.count()}')
        self.stdout.write(f'Total Stations: {Station.objects.count()}')
        
        self.stdout.write(f'\nMetro Lines Summary:')
        for line in all_lines.order_by('name'):
            station_count = line.stations.count()
            status = '✓ Active' if line.is_service_active else '✗ Inactive'
            purchase = '✓ Enabled' if line.ticket_purchase_enabled else '✗ Disabled'
            self.stdout.write(f'\n  {line.name}:')
            self.stdout.write(f'    Stations: {station_count}')
            self.stdout.write(f'    Service: {status} | Ticket Purchase: {purchase}')
            if line.description:
                self.stdout.write(f'    Description: {line.description}')
        
        if total_created_lines > 0:
            self.stdout.write(self.style.SUCCESS(f'\n✓ Created {total_created_lines} new metro line(s)'))
        if total_created_stations > 0:
            self.stdout.write(self.style.SUCCESS(f'✓ Created {total_created_stations} new station(s)'))
        if total_updated_stations > 0:
            self.stdout.write(self.style.WARNING(f'→ Updated {total_updated_stations} station(s)'))
            
        self.stdout.write(self.style.SUCCESS('\n✓ Database seeding complete!'))
