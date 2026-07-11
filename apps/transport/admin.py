from django.contrib import admin
from .models import Bus, Route, Waypoint, StudentTransportProfile, RouteAssignment, BoardingLog
from .models import StaffTransportProfile, StaffRouteAssignment, StaffBoardingLog


class WaypointInline(admin.TabularInline):
    model = Waypoint
    extra = 1
    fields = ["sequence_number", "location", "waypoint_type", "estimated_time", "estimated_drive_time"]
    ordering = ["sequence_number"]


@admin.register(Bus)
class BusAdmin(admin.ModelAdmin):
    list_display = ["registration_number", "capacity", "model", "driver", "is_active", "passenger_count"]
    list_filter = ["is_active"]
    search_fields = ["registration_number", "model"]


@admin.register(Route)
class RouteAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "bus", "direction", "zone", "stop_count", "student_count", "staff_count", "is_active"]
    list_filter = ["direction", "is_active", "zone"]
    search_fields = ["name", "code"]
    inlines = [WaypointInline]
    fieldsets = [
        (None, {"fields": ["name", "code", "bus", "direction", "zone", "is_active"]}),
        ("Start / Stop", {"fields": ["start_location", "start_time", "end_location", "end_time"]}),
    ]


@admin.register(Waypoint)
class WaypointAdmin(admin.ModelAdmin):
    list_display = ["__str__", "route", "sequence_number", "waypoint_type", "estimated_time"]
    list_filter = ["waypoint_type", "route"]
    search_fields = ["location__address_label", "location__street_name"]
    autocomplete_fields = ["route", "location"]


@admin.register(StudentTransportProfile)
class StudentTransportProfileAdmin(admin.ModelAdmin):
    list_display = ["student", "zone", "location", "preferred_pickup_time", "preferred_dropoff_time", "is_active"]
    list_filter = ["zone", "is_active"]
    search_fields = ["student__student_id", "student__user__username"]
    autocomplete_fields = ["student", "location", "zone"]


@admin.register(RouteAssignment)
class RouteAssignmentAdmin(admin.ModelAdmin):
    list_display = ["student_profile", "route", "pickup_order", "dropoff_order", "is_active"]
    list_filter = ["route", "is_active"]
    autocomplete_fields = ["student_profile", "route", "pickup_waypoint", "dropoff_waypoint"]


@admin.register(BoardingLog)
class BoardingLogAdmin(admin.ModelAdmin):
    list_display = ["assignment", "date", "pickup_status", "dropoff_status"]
    list_filter = ["pickup_status", "dropoff_status", "date"]


@admin.register(StaffTransportProfile)
class StaffTransportProfileAdmin(admin.ModelAdmin):
    list_display = ["staff", "zone", "location", "preferred_pickup_time", "preferred_dropoff_time", "is_active"]
    list_filter = ["zone", "is_active"]
    search_fields = ["staff__staff_id", "staff__user__username"]
    autocomplete_fields = ["staff", "location", "zone"]


@admin.register(StaffRouteAssignment)
class StaffRouteAssignmentAdmin(admin.ModelAdmin):
    list_display = ["staff_profile", "route", "pickup_order", "dropoff_order", "boarding_point", "is_active"]
    list_filter = ["route", "is_active"]
    autocomplete_fields = ["staff_profile", "route", "pickup_waypoint", "dropoff_waypoint", "boarding_point"]


@admin.register(StaffBoardingLog)
class StaffBoardingLogAdmin(admin.ModelAdmin):
    list_display = ["assignment", "date", "pickup_status", "dropoff_status"]
    list_filter = ["pickup_status", "dropoff_status", "date"]
