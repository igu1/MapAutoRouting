import os

from django.conf import settings
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.http import JsonResponse
from .models import Bus, Route, Waypoint, StudentTransportProfile, RouteAssignment
from .models import StaffTransportProfile, StaffRouteAssignment
from apps.core.models import Zone
from apps.core import maps
from . import services


@login_required
def dashboard(request):
    zones = Zone.objects.filter(is_active=True)
    total_buses = Bus.objects.filter(is_active=True).count()
    total_routes = Route.objects.filter(is_active=True).count()
    total_students = StudentTransportProfile.objects.filter(is_active=True).count()
    assigned_students = RouteAssignment.objects.filter(is_active=True).count()
    unassigned_students = total_students - assigned_students
    total_staff = StaffTransportProfile.objects.filter(is_active=True).count()
    assigned_staff = StaffRouteAssignment.objects.filter(is_active=True).count()
    unassigned_staff = total_staff - assigned_staff

    zone_data = []
    for zone in zones:
        zone_data.append({
            "zone": zone,
            "student_count": zone.student_count(),
            "route_count": zone.routes.filter(is_active=True).count(),
        })

    return render(request, "transport/dashboard.html", {
        "total_buses": total_buses,
        "total_routes": total_routes,
        "total_students": total_students,
        "assigned_students": assigned_students,
        "unassigned_students": unassigned_students,
        "total_staff": total_staff,
        "assigned_staff": assigned_staff,
        "unassigned_staff": unassigned_staff,
        "zone_data": zone_data,
    })


@login_required
def route_list(request):
    routes = Route.objects.select_related("bus", "zone").prefetch_related("waypoints", "assignments").all()
    return render(request, "transport/route_list.html", {"routes": routes})


@login_required
def route_detail(request, route_id):
    route = get_object_or_404(
        Route.objects.select_related("bus", "zone")
        .prefetch_related("waypoints__location", "assignments__student_profile__student"),
        pk=route_id,
    )
    waypoints = route.waypoints.select_related("location").order_by("sequence_number")
    student_assignments = route.assignments.filter(is_active=True).select_related(
        "student_profile__student__user", "student_profile__location",
        "pickup_waypoint__location", "dropoff_waypoint__location",
    ).order_by("pickup_order")
    staff_assignments = route.staff_assignments.filter(is_active=True).select_related(
        "staff_profile__staff__user", "staff_profile__location",
        "pickup_waypoint__location", "dropoff_waypoint__location", "boarding_point",
    ).order_by("pickup_order")

    wp_students = {}
    for a in student_assignments:
        if a.pickup_waypoint_id:
            name = a.student_profile.student.user.get_full_name() or a.student_profile.student.user.username
            wp_students.setdefault(a.pickup_waypoint_id, []).append({
                "name": name,
                "grade": a.student_profile.student.grade,
                "id": a.student_profile.student.student_id,
            })

    total_students = sum(len(v) for v in wp_students.values())

    waypoints_with_students = []
    for wp in waypoints:
        waypoints_with_students.append({
            "wp": wp,
            "students": wp_students.get(wp.id, []),
        })

    start_location = route.start_location
    end_location = route.end_location

    return render(request, "transport/route_detail.html", {
        "route": route,
        "waypoints": waypoints,
        "wp_students": wp_students,
        "total_students": total_students,
        "waypoints_with_students": waypoints_with_students,
        "staff_assignments": staff_assignments,
        "start_location": start_location,
        "end_location": end_location,
        "map_waypoints_json": _waypoints_json(waypoints),
        "map_people_json": _people_json(student_assignments, staff_assignments),
    })


@login_required
def route_geometry_json(request, route_id):
    route = get_object_or_404(Route, pk=route_id)
    waypoints = list(route.waypoints.select_related("location").order_by("sequence_number"))
    path = []
    if route.start_location:
        path.append(route.start_location)
    path.extend(waypoints)
    if route.end_location:
        path.append(route.end_location)
    geometry, source = maps.get_route_geometry(path)
    return JsonResponse({"geometry": geometry, "source": source})


@login_required
def route_sequence_manage(request, route_id):
    route = get_object_or_404(
        Route.objects.prefetch_related("waypoints__location"),
        pk=route_id,
    )
    waypoints = route.waypoints.select_related("location").order_by("sequence_number")

    if request.method == "POST":
        action = request.POST.get("action")

        if action == "reorder":
            ids_str = request.POST.get("waypoint_ids", "")
            if ids_str:
                new_order_ids = [int(x) for x in ids_str.split(",") if x.strip().isdigit()]
                temp_offset = 1000000
                for new_seq, wp_id in enumerate(new_order_ids, start=1):
                    Waypoint.objects.filter(pk=wp_id, route=route).update(
                        sequence_number=temp_offset + new_seq,
                    )
                for new_seq, wp_id in enumerate(new_order_ids, start=1):
                    Waypoint.objects.filter(pk=wp_id, route=route).update(sequence_number=new_seq)
                messages.success(request, "Waypoint order updated.")

        elif action == "recalculate":
            services.recalculate_route_waypoints(route)
            messages.success(request, "Route timings recalculated.")

        elif action == "auto_sequence":
            services.auto_sequence_students(route)
            services.auto_sequence_staff(route)
            messages.success(request, "Student & staff pickup/dropoff order re-sequenced.")

        return redirect("route_sequence_manage", route_id=route.id)

    return render(request, "transport/route_sequence_manage.html", {
        "route": route,
        "waypoints": waypoints,
        "start_location": route.start_location,
        "end_location": route.end_location,
        "map_waypoints_json": _waypoints_json(waypoints),
    })


@login_required
def student_transport_form(request):
    if request.method == "POST":
        student_profile_id = request.POST.get("student_profile")
        route_id = request.POST.get("route")
        student_profile = get_object_or_404(StudentTransportProfile, pk=student_profile_id, is_active=True)
        route = get_object_or_404(Route, pk=route_id, is_active=True)

        assignment = services.assign_student_to_route(student_profile, route)
        messages.success(request, f"{student_profile.student} assigned to route {route.code} (Pickup #{assignment.pickup_order}).")
        return redirect("route_detail", route_id=route.id)

    students = StudentTransportProfile.objects.filter(is_active=True).select_related(
        "student__user", "location", "zone",
    )
    routes = Route.objects.filter(is_active=True).select_related("bus", "zone")

    return render(request, "transport/student_transport_form.html", {
        "students": students,
        "routes": routes,
    })


@login_required
def auto_allocate_student(request, student_profile_id):
    student_profile = get_object_or_404(StudentTransportProfile, pk=student_profile_id)
    assignment = services.auto_allocate_student_to_best_route(student_profile)
    if assignment:
        messages.success(request, f"Auto-allocated {student_profile.student} to route {assignment.route.code}.")
    else:
        messages.error(request, "Could not auto-allocate. Check if routes have capacity.")
    return redirect("dashboard")


@login_required
def staff_boarding_list(request):
    staff = StaffTransportProfile.objects.filter(is_active=True).select_related(
        "staff__user", "location", "zone",
    ).prefetch_related("assignments__route")
    return render(request, "transport/staff_boarding_list.html", {"staff_list": staff})


@login_required
def staff_boarding_form(request):
    if request.method == "POST":
        staff_profile_id = request.POST.get("staff_profile")
        route_id = request.POST.get("route")
        staff_profile = get_object_or_404(StaffTransportProfile, pk=staff_profile_id, is_active=True)
        route = get_object_or_404(Route, pk=route_id, is_active=True)

        assignment = services.assign_staff_to_route(staff_profile, route)
        messages.success(request, f"{staff_profile.staff} assigned to route {route.code} (Pickup #{assignment.pickup_order}).")
        return redirect("route_detail", route_id=route.id)

    staff_profiles = StaffTransportProfile.objects.filter(is_active=True).select_related(
        "staff__user", "location", "zone",
    )
    routes = Route.objects.filter(is_active=True).select_related("bus", "zone")

    return render(request, "transport/staff_boarding_form.html", {
        "staff_profiles": staff_profiles,
        "routes": routes,
    })


@login_required
def auto_allocate_staff(request, staff_profile_id):
    staff_profile = get_object_or_404(StaffTransportProfile, pk=staff_profile_id)
    assignment = services.auto_allocate_staff_to_best_route(staff_profile)
    if assignment:
        messages.success(request, f"Auto-allocated {staff_profile.staff} to route {assignment.route.code}.")
    else:
        messages.error(request, "Could not auto-allocate staff. Check if routes have capacity.")
    return redirect("staff_boarding_list")


@login_required
def route_simulator(request, route_id):
    route = get_object_or_404(
        Route.objects.select_related("bus", "zone")
        .prefetch_related(
            "waypoints__location",
            "assignments__student_profile__student__user",
        ),
        pk=route_id,
    )
    waypoints_qs = route.waypoints.select_related("location").order_by("sequence_number")

    wp_students = {}
    for a in route.assignments.filter(is_active=True):
        if a.pickup_waypoint_id:
            wp_students.setdefault(a.pickup_waypoint_id, []).append({
                "name": a.student_profile.student.user.get_full_name() or a.student_profile.student.user.username,
                "grade": a.student_profile.student.grade,
                "id": a.student_profile.student.student_id,
            })

    waypoints_data = []
    if route.start_location:
        waypoints_data.append({
            "lat": route.start_location.latitude,
            "lng": route.start_location.longitude,
            "label": route.start_location.display_address,
            "type": "depot",
            "students": [],
        })
    for wp in waypoints_qs:
        waypoints_data.append({
            "lat": wp.location.latitude,
            "lng": wp.location.longitude,
            "label": wp.location.display_address,
            "type": "stop",
            "wp_id": wp.id,
            "students": wp_students.get(wp.id, []),
        })
    if route.end_location:
        waypoints_data.append({
            "lat": route.end_location.latitude,
            "lng": route.end_location.longitude,
            "label": route.end_location.display_address,
            "type": "school",
            "students": [],
        })

    return render(request, "transport/route_simulator.html", {
        "route": route,
        "waypoints_data": waypoints_data,
        "google_maps_api_key": getattr(settings, "GOOGLE_MAPS_API_KEY", "") or os.environ.get("GOOGLE_MAPS_API_KEY", ""),
    })


@login_required
def optimize_pickup_route(request, route_id):
    route = get_object_or_404(Route, pk=route_id)
    if request.method == "POST":
        success = services.generate_optimized_pickup_route(route)
        if success:
            services.recalculate_route_waypoints(route)
            messages.success(request, f"Route {route.code} pickup order optimized (school → pickups → school).")
        else:
            messages.error(request, "Could not optimize route. Check that the route has a destination and enrolled passengers.")
    return redirect("route_detail", route_id=route.id)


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
