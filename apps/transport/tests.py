from datetime import time, date, datetime, timedelta
from django.test import TestCase, Client
from django.urls import reverse
from django.contrib.auth.models import User
from django.utils import timezone

from apps.core.models import Zone, Location
from apps.accounts.models import StudentProfile, StaffProfile, DriverProfile
from apps.transport.models import (
    Bus, Route, Waypoint, StudentTransportProfile, RouteAssignment,
    StaffTransportProfile, StaffRouteAssignment, BoardingLog, StaffBoardingLog,
)
from apps.transport import services


# ---------------------------------------------------------------------------
#  Model Tests
# ---------------------------------------------------------------------------

class BusModelTests(TestCase):
    def setUp(self):
        self.driver = DriverProfile.objects.create(
            user=User.objects.create_user("driver", password="pass"),
            license_no="L-001", phone="+974 5555 0001",
        )
        self.bus = Bus.objects.create(
            registration_number="BUS-T-001", capacity=30,
            model="Coaster", driver=self.driver,
        )

    def test_bus_str(self):
        self.assertIn("BUS-T-001", str(self.bus))
        self.assertIn("30 seats", str(self.bus))

    def test_passenger_count_zero(self):
        self.assertEqual(self.bus.passenger_count(), 0)

    def test_passenger_count_with_assignments(self):
        zone = Zone.objects.create(name="Test", code="T99", center_lat=25.0, center_lng=51.0)
        loc = Location.objects.create(zone=zone, street_name="Test St", latitude=25.0, longitude=51.0)
        route = Route.objects.create(name="Test Route", code="R-T99", bus=self.bus, direction="pickup", zone=zone)
        student_user = User.objects.create_user("stu1", password="pass")
        sp = StudentProfile.objects.create(user=student_user, student_id="S-T99", grade="5", section="A")
        stp = StudentTransportProfile.objects.create(student=sp, location=loc, zone=zone)
        services.assign_student_to_route(stp, route)
        self.assertEqual(self.bus.passenger_count(), 1)


class RouteModelTests(TestCase):
    def setUp(self):
        self.bus = Bus.objects.create(registration_number="BUS-R", capacity=25, driver=DriverProfile.objects.create(
            user=User.objects.create_user("driver_r", password="pass"), license_no="L-R", phone="+974 0000",
        ))
        self.route = Route.objects.create(name="Route R", code="R-R", bus=self.bus, direction="pickup")

    def test_route_str(self):
        self.assertIn("Route R", str(self.route))
        self.assertIn("Pickup", str(self.route))

    def test_stop_count(self):
        self.assertEqual(self.route.stop_count(), 0)

    def test_total_distance_no_waypoints(self):
        self.assertEqual(self.route.total_distance(), 0)

    def test_total_time_no_waypoints(self):
        self.assertEqual(self.route.total_time(), 0)

    def test_passenger_counts(self):
        self.assertEqual(self.route.student_count(), 0)
        self.assertEqual(self.route.staff_count(), 0)
        self.assertEqual(self.route.total_passenger_count(), 0)


class WaypointModelTests(TestCase):
    def setUp(self):
        zone = Zone.objects.create(name="WZ", code="WZ", center_lat=25.0, center_lng=51.0)
        self.loc = Location.objects.create(zone=zone, street_name="Main St", latitude=25.28, longitude=51.53)
        bus = Bus.objects.create(registration_number="BUS-W", capacity=20, driver=DriverProfile.objects.create(
            user=User.objects.create_user("driver_w", password="pass"), license_no="L-W", phone="+974 1111",
        ))
        self.route = Route.objects.create(name="W Route", code="R-W", bus=bus, direction="pickup")
        self.wp = Waypoint.objects.create(
            route=self.route, location=self.loc, sequence_number=1,
            waypoint_type="pickup", estimated_time=time(6, 30),
            estimated_drive_time=0, estimated_distance_from_prev=0,
        )

    def test_waypoint_str(self):
        self.assertIn("#1", str(self.wp))


# ---------------------------------------------------------------------------
#  Service Tests
# ---------------------------------------------------------------------------

class RecalculateRouteWaypointsTests(TestCase):
    def setUp(self):
        self.zone = Zone.objects.create(name="RZ", code="RZ", center_lat=25.28, center_lng=51.53)
        self.loc1 = Location.objects.create(zone=self.zone, street_name="A St", latitude=25.28, longitude=51.53)
        self.loc2 = Location.objects.create(zone=self.zone, street_name="B St", latitude=25.29, longitude=51.52)
        self.loc3 = Location.objects.create(zone=self.zone, street_name="C St", latitude=25.30, longitude=51.51)
        bus = Bus.objects.create(registration_number="BUS-REC", capacity=25, driver=DriverProfile.objects.create(
            user=User.objects.create_user("driver_rec", password="pass"), license_no="L-REC", phone="+974 2222",
        ))
        self.route = Route.objects.create(name="Rec Route", code="R-REC", bus=bus, direction="pickup")
        self.wp1 = Waypoint.objects.create(route=self.route, location=self.loc1, sequence_number=1, waypoint_type="pickup")
        self.wp2 = Waypoint.objects.create(route=self.route, location=self.loc2, sequence_number=2, waypoint_type="pickup")
        self.wp3 = Waypoint.objects.create(route=self.route, location=self.loc3, sequence_number=3, waypoint_type="dropoff")

    def test_recalculates_first_waypoint(self):
        services.recalculate_route_waypoints(self.route)
        self.wp1.refresh_from_db()
        self.assertEqual(self.wp1.estimated_drive_time, 0)
        self.assertEqual(self.wp1.estimated_distance_from_prev, 0)
        self.assertEqual(self.wp1.estimated_time, time(6, 30))

    def test_recalculates_subsequent_waypoints(self):
        services.recalculate_route_waypoints(self.route)
        self.wp2.refresh_from_db()
        self.assertGreater(self.wp2.estimated_drive_time, 0)
        self.assertGreater(self.wp2.estimated_distance_from_prev, 0)
        self.assertIsNotNone(self.wp2.estimated_time)

    def test_empty_route_does_not_error(self):
        empty_route = Route.objects.create(name="Empty", code="R-EMP", bus=Bus.objects.create(
            registration_number="BUS-EMP", capacity=10, driver=DriverProfile.objects.create(
                user=User.objects.create_user("driver_emp", password="pass"), license_no="L-EMP", phone="+974 3333",
            ),
        ), direction="pickup")
        services.recalculate_route_waypoints(empty_route)


class AssignAndSequenceTests(TestCase):
    def setUp(self):
        self.zone = Zone.objects.create(name="AS Z", code="ASZ", center_lat=25.28, center_lng=51.53)
        self.loc = Location.objects.create(zone=self.zone, street_name="School", latitude=25.2854, longitude=51.5310)
        self.student_loc = Location.objects.create(zone=self.zone, street_name="Home", latitude=25.2800, longitude=51.5300)
        self.staff_loc = Location.objects.create(zone=self.zone, street_name="Staff Home", latitude=25.2900, longitude=51.5250)
        bus = Bus.objects.create(registration_number="BUS-AS", capacity=30, driver=DriverProfile.objects.create(
            user=User.objects.create_user("driver_as", password="pass"), license_no="L-AS", phone="+974 4444",
        ))
        self.route = Route.objects.create(name="AS Route", code="R-AS", bus=bus, direction="pickup", zone=self.zone)
        Waypoint.objects.create(route=self.route, location=self.loc, sequence_number=1, waypoint_type="pickup")

        student_user = User.objects.create_user("student_as", password="pass")
        sp = StudentProfile.objects.create(user=student_user, student_id="S-AS", grade="5", section="A")
        self.student_tp = StudentTransportProfile.objects.create(student=sp, location=self.student_loc, zone=self.zone)

        staff_user = User.objects.create_user("staff_as", password="pass")
        stp = StaffProfile.objects.create(user=staff_user, staff_id="STF-AS", department="Math", designation="Teacher")
        self.staff_tp = StaffTransportProfile.objects.create(staff=stp, location=self.staff_loc, zone=self.zone)

    def test_assign_student_creates_assignment(self):
        assignment = services.assign_student_to_route(self.student_tp, self.route)
        self.assertEqual(assignment.student_profile, self.student_tp)
        self.assertEqual(assignment.route, self.route)
        self.assertTrue(assignment.is_active)

    def test_assign_student_auto_sequences(self):
        assignment = services.assign_student_to_route(self.student_tp, self.route)
        assignment.refresh_from_db()
        self.assertGreater(assignment.pickup_order, 0)
        self.assertIsNotNone(assignment.pickup_waypoint)

    def test_assign_staff_creates_assignment(self):
        assignment = services.assign_staff_to_route(self.staff_tp, self.route)
        assignment.refresh_from_db()
        self.assertEqual(assignment.staff_profile, self.staff_tp)
        self.assertEqual(assignment.route, self.route)
        self.assertTrue(assignment.is_active)
        self.assertIsNotNone(assignment.boarding_point)

    def test_auto_sequence_students_with_no_assignments(self):
        services.auto_sequence_students(self.route)

    def test_auto_sequence_staff_with_no_assignments(self):
        services.auto_sequence_staff(self.route)


class AutoAllocateTests(TestCase):
    def setUp(self):
        self.zone_a = Zone.objects.create(name="Zone A", code="ZA", center_lat=25.28, center_lng=51.53)
        self.zone_b = Zone.objects.create(name="Zone B", code="ZB", center_lat=25.33, center_lng=51.53)
        self.loc_a = Location.objects.create(zone=self.zone_a, street_name="A St", latitude=25.28, longitude=51.53)
        self.loc_b = Location.objects.create(zone=self.zone_b, street_name="B St", latitude=25.33, longitude=51.53)
        bus_a = Bus.objects.create(registration_number="BUS-AA-A", capacity=30, driver=DriverProfile.objects.create(
            user=User.objects.create_user("driver_aa1", password="pass"), license_no="L-AA1", phone="+974 6666",
        ))
        bus_b = Bus.objects.create(registration_number="BUS-AA-B", capacity=30, driver=DriverProfile.objects.create(
            user=User.objects.create_user("driver_aa2", password="pass"), license_no="L-AA2", phone="+974 7777",
        ))
        self.route_a = Route.objects.create(name="Route A", code="R-AA-A", bus=bus_a, direction="pickup", zone=self.zone_a)
        self.route_b = Route.objects.create(name="Route B", code="R-AA-B", bus=bus_b, direction="pickup", zone=self.zone_b)
        Waypoint.objects.create(route=self.route_a, location=self.loc_a, sequence_number=1, waypoint_type="pickup")
        Waypoint.objects.create(route=self.route_b, location=self.loc_b, sequence_number=1, waypoint_type="pickup")

        student_user = User.objects.create_user("student_aa", password="pass")
        sp = StudentProfile.objects.create(user=student_user, student_id="S-AA", grade="5", section="A")
        self.student_tp = StudentTransportProfile.objects.create(student=sp, location=self.loc_a, zone=self.zone_a)

        staff_user = User.objects.create_user("staff_aa", password="pass")
        stfp = StaffProfile.objects.create(user=staff_user, staff_id="STF-AA", department="Science", designation="Teacher")
        self.staff_tp = StaffTransportProfile.objects.create(staff=stfp, location=self.loc_b, zone=self.zone_b)

    def test_auto_allocate_student_to_matching_zone(self):
        assignment = services.auto_allocate_student_to_best_route(self.student_tp)
        self.assertIsNotNone(assignment)
        self.assertEqual(assignment.route.zone, self.zone_a)

    def test_auto_allocate_student_no_capacity(self):
        self.route_a.bus.capacity = 0
        self.route_a.bus.save()
        self.route_b.bus.capacity = 0
        self.route_b.bus.save()
        assignment = services.auto_allocate_student_to_best_route(self.student_tp)
        self.assertIsNone(assignment)

    def test_auto_allocate_staff_to_matching_zone(self):
        assignment = services.auto_allocate_staff_to_best_route(self.staff_tp)
        self.assertIsNotNone(assignment)
        self.assertEqual(assignment.route.zone, self.zone_b)

    def test_auto_allocate_staff_no_routes_in_zone(self):
        self.route_b.is_active = False
        self.route_b.save()
        assignment = services.auto_allocate_staff_to_best_route(self.staff_tp)
        self.assertIsNotNone(assignment)


class BoardingLogTests(TestCase):
    def setUp(self):
        zone = Zone.objects.create(name="BL Z", code="BLZ", center_lat=25.28, center_lng=51.53)
        loc = Location.objects.create(zone=zone, street_name="Test St", latitude=25.28, longitude=51.53)
        bus = Bus.objects.create(registration_number="BUS-BL", capacity=30, driver=DriverProfile.objects.create(
            user=User.objects.create_user("driver_bl", password="pass"), license_no="L-BL", phone="+974 8888",
        ))
        self.route = Route.objects.create(name="BL Route", code="R-BL", bus=bus, direction="pickup", zone=zone)
        Waypoint.objects.create(route=self.route, location=loc, sequence_number=1, waypoint_type="pickup")
        student_user = User.objects.create_user("student_bl", password="pass")
        sp = StudentProfile.objects.create(user=student_user, student_id="S-BL", grade="5", section="A")
        stp = StudentTransportProfile.objects.create(student=sp, location=loc, zone=zone)
        self.assignment = services.assign_student_to_route(stp, self.route)

    def test_get_or_create_boarding_logs_creates_logs(self):
        created = services.get_or_create_boarding_logs(self.route, for_date=date.today())
        self.assertGreater(created["students"], 0)

    def test_get_or_create_boarding_logs_idempotent(self):
        services.get_or_create_boarding_logs(self.route, for_date=date.today())
        created = services.get_or_create_boarding_logs(self.route, for_date=date.today())
        self.assertEqual(created["students"], 0)

    def test_get_boarding_summary(self):
        services.get_or_create_boarding_logs(self.route, for_date=date.today())
        summary = services.get_boarding_summary(self.route, for_date=date.today())
        self.assertIn("student_pickup", summary)
        self.assertIn("student_dropoff", summary)
        self.assertEqual(summary["student_pickup"]["pending"], 1)

    def test_toggle_boarding_status(self):
        services.get_or_create_boarding_logs(self.route, for_date=date.today())
        log = BoardingLog.objects.get(assignment=self.assignment, date=date.today())
        result = services.toggle_boarding_status(log.id, "student", "pickup_status", "boarded")
        self.assertEqual(result["status"], "boarded")
        log.refresh_from_db()
        self.assertEqual(log.pickup_status, "boarded")
        self.assertIsNotNone(log.pickup_time)

    def test_toggle_boarding_status_arrived(self):
        services.get_or_create_boarding_logs(self.route, for_date=date.today())
        log = BoardingLog.objects.get(assignment=self.assignment, date=date.today())
        result = services.toggle_boarding_status(log.id, "student", "dropoff_status", "arrived")
        self.assertEqual(result["status"], "arrived")
        log.refresh_from_db()
        self.assertEqual(log.dropoff_status, "arrived")
        self.assertIsNotNone(log.dropoff_time)


# ---------------------------------------------------------------------------
#  View Tests
# ---------------------------------------------------------------------------

class ViewTestBase(TestCase):
    def setUp(self):
        self.client = Client()
        self.user = User.objects.create_user("testuser", password="testpass123")
        self.zone = Zone.objects.create(name="VZ", code="VZ", center_lat=25.28, center_lng=51.53)
        self.loc = Location.objects.create(zone=self.zone, street_name="View St", latitude=25.28, longitude=51.53)
        bus = Bus.objects.create(registration_number="BUS-V", capacity=30, driver=DriverProfile.objects.create(
            user=User.objects.create_user("driver_v", password="pass"), license_no="L-V", phone="+974 9999",
        ))
        self.route = Route.objects.create(name="V Route", code="R-V", bus=bus, direction="pickup", zone=self.zone)
        Waypoint.objects.create(route=self.route, location=self.loc, sequence_number=1, waypoint_type="pickup")


class DashboardViewTests(ViewTestBase):
    def test_dashboard_requires_login(self):
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 302)

    def test_dashboard_loads(self):
        self.client.login(username="testuser", password="testpass123")
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Transport Dashboard")

    def test_dashboard_contains_stats(self):
        self.client.login(username="testuser", password="testpass123")
        response = self.client.get(reverse("dashboard"))
        self.assertContains(response, "Buses")
        self.assertContains(response, "Routes")
        self.assertContains(response, "Students")


class RouteListViewTests(ViewTestBase):
    def test_route_list_loads(self):
        self.client.login(username="testuser", password="testpass123")
        response = self.client.get(reverse("route_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "V Route")

    def test_route_list_empty(self):
        self.route.is_active = False
        self.route.save()
        self.client.login(username="testuser", password="testpass123")
        response = self.client.get(reverse("route_list"))
        self.assertEqual(response.status_code, 200)


class RouteDetailViewTests(ViewTestBase):
    def test_route_detail_loads(self):
        self.client.login(username="testuser", password="testpass123")
        response = self.client.get(reverse("route_detail", args=[self.route.id]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "V Route")

    def test_route_detail_404(self):
        self.client.login(username="testuser", password="testpass123")
        response = self.client.get(reverse("route_detail", args=[9999]))
        self.assertEqual(response.status_code, 404)


class RouteGeometryViewTests(ViewTestBase):
    def test_geometry_endpoint_requires_login(self):
        response = self.client.get(reverse("route_geometry_json", args=[self.route.id]))
        self.assertEqual(response.status_code, 302)

    def test_geometry_endpoint_returns_json(self):
        self.client.login(username="testuser", password="testpass123")
        loc2 = Location.objects.create(zone=self.zone, street_name="Second St", latitude=25.29, longitude=51.52)
        Waypoint.objects.create(route=self.route, location=loc2, sequence_number=2, waypoint_type="dropoff")
        response = self.client.get(reverse("route_geometry_json", args=[self.route.id]))
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("geometry", data)
        self.assertIn("source", data)
        self.assertGreaterEqual(len(data["geometry"]), 2)


class RouteSequenceManageViewTests(ViewTestBase):
    def test_sequence_manage_loads(self):
        self.client.login(username="testuser", password="testpass123")
        response = self.client.get(reverse("route_sequence_manage", args=[self.route.id]))
        self.assertEqual(response.status_code, 200)

    def test_sequence_manage_reorder(self):
        self.client.login(username="testuser", password="testpass123")
        loc2 = Location.objects.create(zone=self.zone, street_name="Second St", latitude=25.29, longitude=51.52)
        loc3 = Location.objects.create(zone=self.zone, street_name="Third St", latitude=25.30, longitude=51.51)
        Waypoint.objects.create(route=self.route, location=loc2, sequence_number=2, waypoint_type="dropoff")
        Waypoint.objects.create(route=self.route, location=loc3, sequence_number=3, waypoint_type="dropoff")
        wps = list(self.route.waypoints.order_by("sequence_number"))
        ids = ",".join(str(wp.id) for wp in reversed(wps))
        response = self.client.post(
            reverse("route_sequence_manage", args=[self.route.id]),
            {"action": "reorder", "waypoint_ids": ids},
        )
        self.assertEqual(response.status_code, 302)

    def test_sequence_manage_recalculate(self):
        self.client.login(username="testuser", password="testpass123")
        response = self.client.post(
            reverse("route_sequence_manage", args=[self.route.id]),
            {"action": "recalculate"},
        )
        self.assertEqual(response.status_code, 302)

    def test_sequence_manage_auto_sequence(self):
        self.client.login(username="testuser", password="testpass123")
        response = self.client.post(
            reverse("route_sequence_manage", args=[self.route.id]),
            {"action": "auto_sequence"},
        )
        self.assertEqual(response.status_code, 302)


class StudentEnrollmentViewTests(ViewTestBase):
    def test_enrollment_form_loads(self):
        self.client.login(username="testuser", password="testpass123")
        response = self.client.get(reverse("student_transport_form"))
        self.assertEqual(response.status_code, 200)

    def test_enrollment_post(self):
        self.client.login(username="testuser", password="testpass123")
        student_user = User.objects.create_user("enroll_stu", password="pass")
        sp = StudentProfile.objects.create(user=student_user, student_id="S-ENR", grade="5", section="A")
        stp = StudentTransportProfile.objects.create(student=sp, location=self.loc, zone=self.zone)
        response = self.client.post(reverse("student_transport_form"), {
            "student_profile": stp.id,
            "route": self.route.id,
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(RouteAssignment.objects.filter(student_profile=stp, route=self.route).exists())


class StaffEnrollmentViewTests(ViewTestBase):
    def test_staff_list_loads(self):
        self.client.login(username="testuser", password="testpass123")
        response = self.client.get(reverse("staff_boarding_list"))
        self.assertEqual(response.status_code, 200)

    def test_staff_form_loads(self):
        self.client.login(username="testuser", password="testpass123")
        response = self.client.get(reverse("staff_boarding_form"))
        self.assertEqual(response.status_code, 200)

    def test_staff_enrollment_post(self):
        self.client.login(username="testuser", password="testpass123")
        staff_user = User.objects.create_user("enroll_stf", password="pass")
        stfp = StaffProfile.objects.create(user=staff_user, staff_id="STF-ENR", department="Math", designation="Teacher")
        sttp = StaffTransportProfile.objects.create(staff=stfp, location=self.loc, zone=self.zone)
        response = self.client.post(reverse("staff_boarding_form"), {
            "staff_profile": sttp.id,
            "route": self.route.id,
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(StaffRouteAssignment.objects.filter(staff_profile=sttp, route=self.route).exists())


class AutoAllocateViewTests(ViewTestBase):
    def test_auto_allocate_student_view(self):
        self.client.login(username="testuser", password="testpass123")
        student_user = User.objects.create_user("aa_stu", password="pass")
        sp = StudentProfile.objects.create(user=student_user, student_id="S-AAV", grade="5", section="A")
        stp = StudentTransportProfile.objects.create(student=sp, location=self.loc, zone=self.zone)
        response = self.client.get(reverse("auto_allocate_student", args=[stp.id]))
        self.assertEqual(response.status_code, 302)

    def test_auto_allocate_staff_view(self):
        self.client.login(username="testuser", password="testpass123")
        staff_user = User.objects.create_user("aa_stf", password="pass")
        stfp = StaffProfile.objects.create(user=staff_user, staff_id="STF-AAV", department="IT", designation="Support")
        sttp = StaffTransportProfile.objects.create(staff=stfp, location=self.loc, zone=self.zone)
        response = self.client.get(reverse("auto_allocate_staff", args=[sttp.id]))
        self.assertEqual(response.status_code, 302)


class MobileViewTests(ViewTestBase):
    def test_mobile_home_loads(self):
        self.client.login(username="testuser", password="testpass123")
        response = self.client.get(reverse("mobile_home"))
        self.assertEqual(response.status_code, 200)

    def test_mobile_parent_loads(self):
        self.client.login(username="testuser", password="testpass123")
        response = self.client.get(reverse("mobile_parent"))
        self.assertEqual(response.status_code, 200)

    def test_mobile_parent_with_student(self):
        student_user = User.objects.create_user("parent_stu", password="pass")
        sp = StudentProfile.objects.create(user=student_user, student_id="S-PAR", grade="5", section="A")
        stp = StudentTransportProfile.objects.create(student=sp, location=self.loc, zone=self.zone)
        services.assign_student_to_route(stp, self.route)
        self.client.login(username="parent_stu", password="pass")
        response = self.client.get(reverse("mobile_parent"))
        self.assertEqual(response.status_code, 200)

    def test_mobile_driver_redirects_to_detail(self):
        self.client.login(username="testuser", password="testpass123")
        response = self.client.get(reverse("mobile_driver_route"))
        self.assertEqual(response.status_code, 302)

    def test_mobile_driver_with_assigned_bus(self):
        driver_user = User.objects.create_user("driver_mv", password="pass")
        driver = DriverProfile.objects.create(user=driver_user, license_no="L-MV", phone="+974 0000")
        self.route.bus.driver = driver
        self.route.bus.save()
        self.client.login(username="driver_mv", password="pass")
        response = self.client.get(reverse("mobile_driver_route"))
        self.assertEqual(response.status_code, 302)

    def test_mobile_driver_route_detail_loads(self):
        self.client.login(username="testuser", password="testpass123")
        response = self.client.get(reverse("mobile_driver_route_detail", args=[self.route.id]))
        self.assertEqual(response.status_code, 200)

    def test_mobile_toggle_boarding_post(self):
        self.client.login(username="testuser", password="testpass123")
        student_user = User.objects.create_user("toggle_stu", password="pass")
        sp = StudentProfile.objects.create(user=student_user, student_id="S-TOG", grade="5", section="A")
        stp = StudentTransportProfile.objects.create(student=sp, location=self.loc, zone=self.zone)
        assignment = services.assign_student_to_route(stp, self.route)
        log, _ = BoardingLog.objects.get_or_create(assignment=assignment, date=date.today())
        response = self.client.post(reverse("mobile_toggle_boarding"), {
            "log_id": log.id,
            "log_type": "student",
            "status_field": "pickup_status",
            "new_status": "boarded",
        })
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "boarded")

    def test_mobile_toggle_boarding_requires_post(self):
        self.client.login(username="testuser", password="testpass123")
        response = self.client.get(reverse("mobile_toggle_boarding"))
        self.assertEqual(response.status_code, 400)

    def test_mobile_coordinator_loads(self):
        self.client.login(username="testuser", password="testpass123")
        response = self.client.get(reverse("mobile_coordinator"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "summary")
