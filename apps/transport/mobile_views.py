from datetime import date

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse

from apps.accounts.models import StudentProfile, DriverProfile, StaffProfile
from apps.transport.models import (
    Bus, Route, Waypoint,
    StudentTransportProfile, RouteAssignment, BoardingLog,
    StaffTransportProfile, StaffRouteAssignment, StaffBoardingLog,
)
from apps.transport import services


@login_required
def mobile_home(request):
    user = request.user
    has_student = StudentProfile.objects.filter(user=user).exists()
    has_staff = StaffProfile.objects.filter(user=user).exists()
    has_driver = DriverProfile.objects.filter(user=user).exists()
    return render(request, "mobile/home.html", {
        "has_student": has_student,
        "has_staff": has_staff,
        "has_driver": has_driver,
    })


@login_required
def mobile_parent(request):
    student_profiles = StudentProfile.objects.filter(user=request.user)
    children_data = []

    for sp in student_profiles:
        tp = hasattr(sp, "transport_profile") and sp.transport_profile
        if not tp or not tp.is_active:
            children_data.append({"profile": sp, "transport_profile": None})
            continue

        assignment = tp.active_assignment()
        boarding = None
        if assignment:
            boarding = BoardingLog.objects.filter(
                assignment=assignment, date=date.today(),
            ).first()

            if not boarding:
                boarding, _ = BoardingLog.objects.get_or_create(
                    assignment=assignment, date=date.today(),
                )

        waypoint_info = None
        if assignment and assignment.pickup_waypoint:
            wp = assignment.pickup_waypoint
            waypoint_info = {
                "label": wp.location.display_address,
                "eta": wp.estimated_time,
                "lat": wp.location.latitude,
                "lng": wp.location.longitude,
            }

        children_data.append({
            "profile": sp,
            "transport_profile": tp,
            "assignment": assignment,
            "boarding": boarding,
            "waypoint_info": waypoint_info,
        })

    return render(request, "mobile/parent.html", {"children": children_data})


@login_required
def mobile_driver_route(request):
    try:
        driver = DriverProfile.objects.get(user=request.user)
    except DriverProfile.DoesNotExist:
        bus = Bus.objects.filter(is_active=True).first()
        if not bus:
            messages.error(request, "No active buses configured.")
            return redirect("mobile_home")
        route = Route.objects.filter(bus=bus, is_active=True).first()
        if not route:
            messages.error(request, "No active routes configured.")
            return redirect("mobile_home")
        return redirect("mobile_driver_route_detail", route_id=route.id)

    bus = Bus.objects.filter(driver=driver, is_active=True).first()
    if not bus:
        messages.error(request, "No active bus assigned.")
        return redirect("mobile_home")

    route = Route.objects.filter(bus=bus, is_active=True).first()
    if not route:
        messages.error(request, "No active route assigned.")
        return redirect("mobile_home")

    return redirect("mobile_driver_route_detail", route_id=route.id)


@login_required
def mobile_driver_route_detail(request, route_id):
    route = get_object_or_404(
        Route.objects.select_related("bus", "zone"),
        pk=route_id, is_active=True,
    )

    services.get_or_create_boarding_logs(route)

    waypoints = route.waypoints.select_related("location").order_by("sequence_number")

    student_assignments = route.assignments.filter(is_active=True).select_related(
        "student_profile__student__user", "student_profile__location",
        "pickup_waypoint__location",
    ).order_by("pickup_order")

    staff_assignments = route.staff_assignments.filter(is_active=True).select_related(
        "staff_profile__staff__user", "staff_profile__location",
        "boarding_point",
    ).order_by("pickup_order")

    today = date.today()
    student_logs = {
        log.assignment_id: log
        for log in BoardingLog.objects.filter(
            assignment__in=[a.id for a in student_assignments],
            date=today,
        )
    }
    staff_logs = {
        log.assignment_id: log
        for log in StaffBoardingLog.objects.filter(
            assignment__in=[a.id for a in staff_assignments],
            date=today,
        )
    }

    students_with_status = []
    for a in student_assignments:
        log = student_logs.get(a.id)
        students_with_status.append({
            "assignment": a,
            "pickup_status": log.pickup_status if log else "pending",
            "dropoff_status": log.dropoff_status if log else "pending",
            "log_id": log.id if log else None,
        })

    staff_with_status = []
    for a in staff_assignments:
        log = staff_logs.get(a.id)
        staff_with_status.append({
            "assignment": a,
            "pickup_status": log.pickup_status if log else "pending",
            "dropoff_status": log.dropoff_status if log else "pending",
            "log_id": log.id if log else None,
        })

    summary = services.get_boarding_summary(route)

    return render(request, "mobile/driver_route.html", {
        "route": route,
        "waypoints": waypoints,
        "students": students_with_status,
        "staff": staff_with_status,
        "summary": summary,
        "start_location": route.start_location,
        "end_location": route.end_location,
        "map_waypoints_json": _waypoints_json(waypoints),
        "map_people_json": _people_json(student_assignments, staff_assignments),
    })


@login_required
def mobile_toggle_boarding(request):
    if request.method != "POST":
        return JsonResponse({"error": "POST required"}, status=400)

    log_id = int(request.POST.get("log_id", 0))
    log_type = request.POST.get("log_type", "student")  # "student" or "staff"
    status_field = request.POST.get("status_field", "pickup_status")  # "pickup_status" or "dropoff_status"
    new_status = request.POST.get("new_status", "boarded")

    result = services.toggle_boarding_status(log_id, log_type, status_field, new_status)
    return JsonResponse(result)


@login_required
def mobile_coordinator(request):
    routes = Route.objects.filter(is_active=True).select_related("bus", "zone")

    route_data = []
    for route in routes:
        services.get_or_create_boarding_logs(route)
        summary = services.get_boarding_summary(route)
        waypoints = route.waypoints.select_related("location").order_by("sequence_number")
        route_data.append({
            "route": route,
            "summary": summary,
            "student_count": route.student_count(),
            "staff_count": route.staff_count(),
            "stop_count": route.stop_count(),
            "total_distance": route.total_distance(),
            "first_stop": waypoints.first(),
            "start_location": route.start_location,
            "end_location": route.end_location,
        })

    all_routes_summary = _aggregate_summary(route_data)
    return render(request, "mobile/coordinator.html", {
        "route_data": route_data,
        "all_summary": all_routes_summary,
    })


def _aggregate_summary(route_data):
    def sum_dicts(dicts, key):
        result = {"pending": 0, "boarded": 0, "arrived": 0, "absent": 0}
        for d in dicts:
            for k in result:
                result[k] += d.get(key, {}).get(k, 0)
        return result

    return {
        "student_pickup": sum_dicts([r["summary"] for r in route_data], "student_pickup"),
        "student_dropoff": sum_dicts([r["summary"] for r in route_data], "student_dropoff"),
        "staff_pickup": sum_dicts([r["summary"] for r in route_data], "staff_pickup"),
        "staff_dropoff": sum_dicts([r["summary"] for r in route_data], "staff_dropoff"),
    }


def _waypoints_json(waypoints):
    return [
        {
            "id": wp.id,
            "seq": wp.sequence_number,
            "lat": wp.location.latitude,
            "lng": wp.location.longitude,
            "label": wp.location.display_address,
            "type": wp.waypoint_type,
            "time": wp.estimated_time.strftime("%H:%M") if wp.estimated_time else "",
            "drive_time": wp.estimated_drive_time or 0,
            "dist": wp.estimated_distance_from_prev or 0,
            "drive_time_to_end": wp.estimated_drive_time_to_end or 0,
            "dist_to_end": wp.estimated_distance_to_end or 0,
        }
        for wp in waypoints
    ]


def _people_json(student_assignments, staff_assignments):
    markers = []
    for a in student_assignments:
        loc = a.student_profile.location
        markers.append({
            "name": str(a.student_profile.student),
            "role": "student",
            "order": a.pickup_order,
            "lat": loc.latitude,
            "lng": loc.longitude,
            "label": loc.display_address,
        })
    for a in staff_assignments:
        loc = a.boarding_point or a.staff_profile.location
        markers.append({
            "name": str(a.staff_profile.staff),
            "role": "staff",
            "order": a.pickup_order,
            "lat": loc.latitude,
            "lng": loc.longitude,
            "label": loc.display_address,
        })
    return markers
