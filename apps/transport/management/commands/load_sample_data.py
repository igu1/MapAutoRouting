from datetime import time as time_obj
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from apps.core.models import Zone, Location
from apps.accounts.models import StudentProfile, StaffProfile, DriverProfile
from apps.transport.models import Bus, Route, Waypoint, StudentTransportProfile, RouteAssignment, BoardingLog
from apps.transport.models import StaffTransportProfile, StaffRouteAssignment, StaffBoardingLog
from apps.transport import services


class Command(BaseCommand):
    help = "Load sample data for the transport module"

    def handle(self, *args, **options):
        self.stdout.write("Loading sample data...")
        self._clear_existing_data()

    def _clear_existing_data(self):
        StaffBoardingLog.objects.all().delete()
        BoardingLog.objects.all().delete()
        StaffRouteAssignment.objects.all().delete()
        RouteAssignment.objects.all().delete()
        Waypoint.objects.all().delete()
        Route.objects.all().delete()
        Bus.objects.all().delete()
        StudentTransportProfile.objects.all().delete()
        StaffTransportProfile.objects.all().delete()
        StudentProfile.objects.all().delete()
        StaffProfile.objects.all().delete()
        DriverProfile.objects.all().delete()
        Location.objects.all().delete()
        Zone.objects.all().delete()

        admin_user, _ = User.objects.get_or_create(username="admin", defaults={"is_staff": True, "is_superuser": True})
        admin_user.set_password("admin123")
        admin_user.save()

        zones_data = [
            ("Al Waab", "Z01", 25.28012, 51.47344),
            ("Al Sadd", "Z02", 25.28669, 51.50182),
            ("West Bay", "Z03", 25.32740, 51.53340),
            ("Al Rayyan", "Z04", 25.29189, 51.42483),
        ]
        zones = {}
        for name, code, lat, lng in zones_data:
            z, _ = Zone.objects.get_or_create(code=code, defaults={"name": name, "center_lat": lat, "center_lng": lng})
            zones[code] = z
            self.stdout.write(f"  Zone: {z}")

        locations_data = [
            ("Z01", "Al Waab Street", "45", "Villa 12", 25.27520, 51.47570),
            ("Z01", "Al Waab Street", "78", "Villa 5", 25.27340, 51.47810),
            ("Z01", "Al Aziziya Street", "22", "Building 3", 25.27800, 51.47020),
            ("Z02", "Al Sadd Street", "10", "Building 8A", 25.28510, 51.50430),
            ("Z02", "Al Mirqab Street", "55", "Villa 7", 25.28200, 51.50700),
            ("Z02", "C-Ring Road", "120", "Building 2B", 25.28980, 51.49910),
            ("Z03", "West Bay Lagoon", "1", "Villa 20", 25.33210, 51.52800),
            ("Z03", "Majlis Al Taawon", "8", "Building 9", 25.32450, 51.53600),
            ("Z03", "Diplomatic Area", "30", "Tower 5", 25.31900, 51.53150),
            ("Z04", "Al Rayyan Road", "15", "Villa 3", 25.29000, 51.42800),
            ("Z04", "Al Gharrafa Street", "40", "Building 6", 25.29500, 51.42100),
            ("Z04", "Education City", "1", "Gate 2", 25.31600, 51.44600),
        ]
        locations = []
        for zone_code, street, num, villa, lat, lng in locations_data:
            loc = Location.objects.create(
                zone=zones[zone_code],
                street_name=street,
                street_number=num,
                building_villa_number=villa,
                latitude=lat,
                longitude=lng,
            )
            locations.append(loc)
            self.stdout.write(f"  Location: {loc}")

        driver_user, _ = User.objects.get_or_create(username="driver1", defaults={"first_name": "Mohammed", "last_name": "Ali"})
        driver_user.set_password("driver123")
        driver_user.save()
        driver, _ = DriverProfile.objects.get_or_create(user=driver_user, defaults={"license_no": "QAT-12345", "phone": "+974 5555 0001"})

        driver2_user, _ = User.objects.get_or_create(username="driver2", defaults={"first_name": "Ahmed", "last_name": "Hassan"})
        driver2_user.set_password("driver123")
        driver2_user.save()
        driver2, _ = DriverProfile.objects.get_or_create(user=driver2_user, defaults={"license_no": "QAT-67890", "phone": "+974 5555 0002"})

        bus1, _ = Bus.objects.get_or_create(registration_number="BUS-001", defaults={"capacity": 30, "model": "Toyota Coaster", "driver": driver})
        bus2, _ = Bus.objects.get_or_create(registration_number="BUS-002", defaults={"capacity": 25, "model": "Nissan Civilian", "driver": driver2})
        self.stdout.write(f"  Buses created: {bus1}, {bus2}")

        school_loc, _ = Location.objects.get_or_create(
            zone=zones["Z01"], street_name="Al Markhiya Street", street_number="1",
            building_villa_number="Doha International School",
            defaults={"latitude": 25.28611, "longitude": 51.48000, "address_label": "Doha International School"},
        )
        depot_loc, _ = Location.objects.get_or_create(
            zone=zones["Z01"], street_name="Garage Road", street_number="1",
            building_villa_number="Bus Depot",
            defaults={"latitude": 25.27000, "longitude": 51.46000, "address_label": "Main Bus Depot"},
        )

        route1, _ = Route.objects.get_or_create(code="R-P-A", defaults={
            "name": "Route A — Morning Pickup",
            "bus": bus1,
            "direction": "pickup",
            "zone": zones["Z01"],
            "start_location": depot_loc,
            "end_location": school_loc,
            "start_time": time_obj(6, 30),
        })
        route2, _ = Route.objects.get_or_create(code="R-P-B", defaults={
            "name": "Route B — Morning Pickup",
            "bus": bus2,
            "direction": "pickup",
            "zone": zones["Z02"],
            "start_location": depot_loc,
            "end_location": school_loc,
            "start_time": time_obj(6, 45),
        })
        self.stdout.write(f"  Routes created: {route1}, {route2}")

        route1_wp = []
        for i, loc in enumerate(locations[:6], start=1):
            wp = Waypoint.objects.create(
                route=route1,
                location=loc,
                sequence_number=i,
                waypoint_type="pickup" if i <= 5 else "dropoff",
            )
            route1_wp.append(wp)
        route2_wp = []
        for i, loc in enumerate(locations[6:], start=1):
            wp = Waypoint.objects.create(
                route=route2,
                location=loc,
                sequence_number=i,
                waypoint_type="pickup",
            )
            route2_wp.append(wp)
        self.stdout.write(f"  Waypoints created: {Waypoint.objects.count()}")

        student_users = [
            ("sara.ahmed", "Sara", "Ahmed", "STU-001", "Grade 5", "Section A"),
            ("omar.khalid", "Omar", "Khalid", "STU-002", "Grade 5", "Section A"),
            ("fatima.hassan", "Fatima", "Hassan", "STU-003", "Grade 7", "Section B"),
            ("ali.mohammed", "Ali", "Mohammed", "STU-004", "Grade 7", "Section B"),
            ("noor.ibrahim", "Noor", "Ibrahim", "STU-005", "Grade 8", "Section C"),
            ("yusuf.ali", "Yusuf", "Ali", "STU-006", "Grade 6", "Section A"),
            ("layla.salem", "Layla", "Salem", "STU-007", "Grade 9", "Section D"),
            ("hamad.abdulla", "Hamad", "Abdulla", "STU-008", "Grade 10", "Section E"),
        ]
        students = []
        for username, first, last, sid, grade, section in student_users:
            user, _ = User.objects.get_or_create(username=username, defaults={"first_name": first, "last_name": last})
            user.set_password("student123")
            user.save()
            sp, _ = StudentProfile.objects.get_or_create(user=user, defaults={"student_id": sid, "grade": grade, "section": section})
            students.append(sp)

        for i, (sp, loc) in enumerate(zip(students, locations)):
            zone = loc.zone
            stp, _ = StudentTransportProfile.objects.get_or_create(
                student=sp, defaults={"location": loc, "zone": zone},
            )
            target_route = route1 if i < 5 else route2
            services.assign_student_to_route(stp, target_route)

        for route in [route1, route2]:
            services.recalculate_route_waypoints(route)

        staff_users = [
            ("john.smith", "John", "Smith", "STF-001", "Science", "Physics Teacher"),
            ("mary.jones", "Mary", "Jones", "STF-002", "Mathematics", "Math Teacher"),
            ("david.brown", "David", "Brown", "STF-003", "English", "English Teacher"),
            ("lisa.wilson", "Lisa", "Wilson", "STF-004", "Administration", "Coordinator"),
            ("james.lee", "James", "Lee", "STF-005", "IT", "IT Support"),
            ("anna.garcia", "Anna", "Garcia", "STF-006", "Library", "Librarian"),
        ]
        staff_profiles = []
        for username, first, last, sid, dept, designation in staff_users:
            user, _ = User.objects.get_or_create(username=username, defaults={"first_name": first, "last_name": last})
            user.set_password("staff123")
            user.save()
            sp, _ = StaffProfile.objects.get_or_create(user=user, defaults={"staff_id": sid, "department": dept, "designation": designation})
            staff_profiles.append(sp)

        for i, (sp, loc) in enumerate(zip(staff_profiles, locations[6:])):
            zone = loc.zone
            stp, _ = StaffTransportProfile.objects.get_or_create(
                staff=sp, defaults={"location": loc, "zone": zone},
            )
            target_route = route1 if i < 3 else route2
            services.assign_staff_to_route(stp, target_route)

        for route in [route1, route2]:
            services.recalculate_route_waypoints(route)
            services.auto_sequence_staff(route)

        for route in [route1, route2]:
            created = services.get_or_create_boarding_logs(route)
            self.stdout.write(f"  Boarding logs for {route.code}: {created}")

        self.stdout.write(self.style.SUCCESS("Sample data loaded successfully!"))
        self.stdout.write("  Admin user: admin / admin123")
        self.stdout.write(f"  Students: {StudentProfile.objects.count()}")
        self.stdout.write(f"  Staff: {StaffProfile.objects.count()}")
        self.stdout.write(f"  Routes: {Route.objects.count()}")
        self.stdout.write(f"  Waypoints: {Waypoint.objects.count()}")
        self.stdout.write(f"  Student Assignments: {RouteAssignment.objects.count()}")
        self.stdout.write(f"  Staff Assignments: {StaffRouteAssignment.objects.count()}")
