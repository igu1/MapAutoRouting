from django.db import models
from apps.core.models import Zone, Location
from apps.accounts.models import StudentProfile, StaffProfile, DriverProfile


class Bus(models.Model):
    registration_number = models.CharField(max_length=20, unique=True)
    capacity = models.PositiveIntegerField(default=50)
    model = models.CharField(max_length=50, blank=True)
    make = models.CharField(max_length=50, blank=True)
    driver = models.ForeignKey(DriverProfile, on_delete=models.SET_NULL, null=True, blank=True, related_name="assigned_buses")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["registration_number"]
        verbose_name = "Bus"
        verbose_name_plural = "Buses"

    def __str__(self):
        return f"{self.registration_number} ({self.capacity} seats)"

    def passenger_count(self):
        students = RouteAssignment.objects.filter(route__bus=self, is_active=True).count()
        staff = StaffRouteAssignment.objects.filter(route__bus=self, is_active=True).count()
        return students + staff


class Route(models.Model):
    DIRECTION_CHOICES = [
        ("pickup", "Pickup"),
        ("dropoff", "Dropoff"),
    ]
    name = models.CharField(max_length=150)
    code = models.CharField(max_length=20, unique=True)
    bus = models.ForeignKey(Bus, on_delete=models.CASCADE, related_name="routes")
    direction = models.CharField(max_length=10, choices=DIRECTION_CHOICES)
    zone = models.ForeignKey(Zone, on_delete=models.SET_NULL, null=True, blank=True, related_name="routes")
    start_location = models.ForeignKey(Location, on_delete=models.SET_NULL, null=True, blank=True, related_name="route_starts", help_text="Bus depot / route origin")
    end_location = models.ForeignKey(Location, on_delete=models.SET_NULL, null=True, blank=True, related_name="route_ends", help_text="School / route destination")
    start_time = models.TimeField(default="06:30", help_text="Bus departure time from start_location")
    end_time = models.TimeField(null=True, blank=True, help_text="Calculated arrival time at end_location")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return f"{self.name} ({self.get_direction_display()})"

    def stop_count(self):
        return self.waypoints.count()

    def student_count(self):
        return self.assignments.filter(is_active=True).count()

    def staff_count(self):
        return self.staff_assignments.filter(is_active=True).count()

    def total_passenger_count(self):
        return self.student_count() + self.staff_count()

    def total_distance(self):
        waypoints = list(self.waypoints.order_by("sequence_number"))
        if not waypoints:
            return 0
        total = sum(wp.estimated_distance_from_prev or 0 for wp in waypoints)
        if self.end_location and waypoints:
            total += waypoints[-1].estimated_distance_to_end or 0
        return round(total, 2)

    def total_time(self):
        waypoints = list(self.waypoints.order_by("sequence_number"))
        if not waypoints:
            return 0
        total = sum(wp.estimated_drive_time or 0 for wp in waypoints)
        if self.end_location and waypoints:
            total += waypoints[-1].estimated_drive_time_to_end or 0
        return round(total, 2)


class Waypoint(models.Model):
    WAYPOINT_TYPE_CHOICES = [
        ("pickup", "Pickup"),
        ("dropoff", "Dropoff"),
        ("both", "Both"),
    ]
    route = models.ForeignKey(Route, on_delete=models.CASCADE, related_name="waypoints")
    location = models.ForeignKey(Location, on_delete=models.CASCADE, related_name="waypoints")
    sequence_number = models.PositiveIntegerField(default=0)
    waypoint_type = models.CharField(max_length=10, choices=WAYPOINT_TYPE_CHOICES, default="pickup")
    estimated_time = models.TimeField(null=True, blank=True, help_text="Calculated arrival time")
    estimated_drive_time = models.FloatField(null=True, blank=True, help_text="Drive time from previous stop in minutes")
    estimated_distance_from_prev = models.FloatField(null=True, blank=True, help_text="Distance from previous stop in km")
    estimated_drive_time_to_end = models.FloatField(null=True, blank=True, help_text="Drive time from this stop to route end_location in minutes (only on last waypoint)")
    estimated_distance_to_end = models.FloatField(null=True, blank=True, help_text="Distance from this stop to route end_location in km (only on last waypoint)")
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["route", "sequence_number"]
        unique_together = [("route", "sequence_number")]

    def __str__(self):
        return f"#{self.sequence_number} {self.location.display_address}"


class StudentTransportProfile(models.Model):
    student = models.OneToOneField(StudentProfile, on_delete=models.CASCADE, related_name="transport_profile")
    location = models.ForeignKey(Location, on_delete=models.CASCADE, related_name="students")
    zone = models.ForeignKey(Zone, on_delete=models.SET_NULL, null=True, blank=True, related_name="students")
    preferred_pickup_time = models.TimeField(null=True, blank=True)
    preferred_dropoff_time = models.TimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.student} — {self.location}"

    def active_assignment(self):
        return self.assignments.filter(is_active=True).first()


class RouteAssignment(models.Model):
    student_profile = models.ForeignKey(StudentTransportProfile, on_delete=models.CASCADE, related_name="assignments")
    route = models.ForeignKey(Route, on_delete=models.CASCADE, related_name="assignments")
    pickup_waypoint = models.ForeignKey(Waypoint, on_delete=models.SET_NULL, null=True, blank=True, related_name="pickup_assignments")
    dropoff_waypoint = models.ForeignKey(Waypoint, on_delete=models.SET_NULL, null=True, blank=True, related_name="dropoff_assignments")
    pickup_order = models.PositiveIntegerField(default=0)
    dropoff_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    assigned_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.student_profile.student} → {self.route.code} (P#{self.pickup_order}/D#{self.dropoff_order})"


class BoardingLog(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("boarded", "Boarded"),
        ("arrived", "Arrived"),
        ("absent", "Absent"),
    ]
    assignment = models.ForeignKey(RouteAssignment, on_delete=models.CASCADE, related_name="boarding_logs")
    date = models.DateField()
    pickup_status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="pending")
    dropoff_status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="pending")
    pickup_time = models.DateTimeField(null=True, blank=True)
    dropoff_time = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        unique_together = [("assignment", "date")]

    def __str__(self):
        return f"{self.assignment} — {self.date}"


class StaffTransportProfile(models.Model):
    staff = models.OneToOneField(StaffProfile, on_delete=models.CASCADE, related_name="transport_profile")
    location = models.ForeignKey(Location, on_delete=models.CASCADE, related_name="staff_members")
    zone = models.ForeignKey(Zone, on_delete=models.SET_NULL, null=True, blank=True, related_name="staff_members")
    preferred_pickup_time = models.TimeField(null=True, blank=True)
    preferred_dropoff_time = models.TimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Staff Transport Profile"
        verbose_name_plural = "Staff Transport Profiles"

    def __str__(self):
        return f"{self.staff} — {self.location}"

    def active_assignment(self):
        return self.assignments.filter(is_active=True).first()


class StaffRouteAssignment(models.Model):
    staff_profile = models.ForeignKey(StaffTransportProfile, on_delete=models.CASCADE, related_name="assignments")
    route = models.ForeignKey(Route, on_delete=models.CASCADE, related_name="staff_assignments")
    pickup_waypoint = models.ForeignKey(Waypoint, on_delete=models.SET_NULL, null=True, blank=True, related_name="staff_pickup_assignments")
    dropoff_waypoint = models.ForeignKey(Waypoint, on_delete=models.SET_NULL, null=True, blank=True, related_name="staff_dropoff_assignments")
    pickup_order = models.PositiveIntegerField(default=0)
    dropoff_order = models.PositiveIntegerField(default=0)
    boarding_point = models.ForeignKey(Location, on_delete=models.SET_NULL, null=True, blank=True, related_name="staff_boarding_assignments", help_text="Staff boarding point location")
    is_active = models.BooleanField(default=True)
    assigned_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Staff Route Assignment"
        verbose_name_plural = "Staff Route Assignments"

    def __str__(self):
        return f"{self.staff_profile.staff} → {self.route.code} (P#{self.pickup_order}/D#{self.dropoff_order})"


class StaffBoardingLog(models.Model):
    STATUS_CHOICES = [
        ("pending", "Pending"),
        ("boarded", "Boarded"),
        ("arrived", "Arrived"),
        ("absent", "Absent"),
    ]
    assignment = models.ForeignKey(StaffRouteAssignment, on_delete=models.CASCADE, related_name="boarding_logs")
    date = models.DateField()
    pickup_status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="pending")
    dropoff_status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="pending")
    pickup_time = models.DateTimeField(null=True, blank=True)
    dropoff_time = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        unique_together = [("assignment", "date")]
        verbose_name = "Staff Boarding Log"
        verbose_name_plural = "Staff Boarding Logs"

    def __str__(self):
        return f"{self.assignment} — {self.date}"
