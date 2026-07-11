from datetime import datetime, timedelta, date
from django.utils import timezone
from apps.core.utils import haversine_distance, estimate_travel_time_minutes
from apps.core.maps import get_route_legs, get_distance_matrix, google_maps_enabled


def recalculate_route_waypoints(route):
    """Recalculate distances and ETAs for all waypoints on a route.
    Uses Google Maps Routes API when configured, falls back to haversine.
    Accounts for start_location (depot) and end_location (school/destination).
    """
    waypoints = list(route.waypoints.order_by("sequence_number"))
    if not waypoints:
        return

    start_time = route.start_time
    if start_time is None:
        start_time = datetime.strptime("06:30", "%H:%M").time()
    elif isinstance(start_time, str):
        start_time = datetime.strptime(start_time, "%H:%M").time()
    start_dt = datetime.combine(date.today(), start_time)

    start_loc = route.start_location
    end_loc = route.end_location

    cumulative_minutes = 0
    from apps.core.maps import _get_single_leg

    for i, wp in enumerate(waypoints):
        if i == 0 and start_loc:
            leg = _get_single_leg(
                (start_loc.latitude, start_loc.longitude),
                (wp.location.latitude, wp.location.longitude),
            )
            wp.estimated_drive_time = leg["duration_min"]
            wp.estimated_distance_from_prev = leg["distance_km"]
            cumulative_minutes += leg["duration_min"]
        elif i == 0:
            wp.estimated_drive_time = 0
            wp.estimated_distance_from_prev = 0
        else:
            prev = waypoints[i - 1]
            leg = _get_single_leg(
                (prev.location.latitude, prev.location.longitude),
                (wp.location.latitude, wp.location.longitude),
            )
            wp.estimated_drive_time = leg["duration_min"]
            wp.estimated_distance_from_prev = leg["distance_km"]
            cumulative_minutes += leg["duration_min"]
        wp.estimated_time = (start_dt + timedelta(minutes=cumulative_minutes)).time()

    if end_loc and waypoints:
        last_wp = waypoints[-1]
        end_leg = _get_single_leg(
            (last_wp.location.latitude, last_wp.location.longitude),
            (end_loc.latitude, end_loc.longitude),
        )
        last_wp.estimated_drive_time_to_end = end_leg["duration_min"]
        last_wp.estimated_distance_to_end = end_leg["distance_km"]
        end_arrival_minutes = cumulative_minutes + end_leg["duration_min"]
        route.end_time = (start_dt + timedelta(minutes=end_arrival_minutes)).time()
    else:
        route.end_time = (start_dt + timedelta(minutes=cumulative_minutes)).time()
        if waypoints:
            last_wp = waypoints[-1]
            last_wp.estimated_drive_time_to_end = 0
            last_wp.estimated_distance_to_end = 0

    for wp in waypoints:
        wp.save(update_fields=[
            "estimated_drive_time", "estimated_distance_from_prev", "estimated_time",
            "estimated_drive_time_to_end", "estimated_distance_to_end",
        ])
    route.save(update_fields=["end_time"])


def _nearest_neighbor_distance(lat1, lng1, lat2, lng2):
    """Distance metric for nearest-neighbor ordering.
    Uses Google Maps driving distance (via cache) when available,
    falls back to haversine.
    """
    if google_maps_enabled():
        from apps.core.maps import _get_single_leg
        leg = _get_single_leg((lat1, lng1), (lat2, lng2))
        if leg and leg["distance_km"] is not None:
            return leg["distance_km"]
    return haversine_distance(lat1, lng1, lat2, lng2)


def auto_sequence_students(route):
    """Nearest-neighbor ordering of students using real road distances
    when Google Maps is configured, haversine fallback.
    """
    waypoints = list(route.waypoints.filter(waypoint_type__in=["pickup", "both"]).order_by("sequence_number"))
    if not waypoints:
        return

    assignments = list(route.assignments.filter(is_active=True))
    if not assignments:
        return

    student_locations = []
    for a in assignments:
        loc = a.student_profile.location
        student_locations.append((a, loc.latitude, loc.longitude))

    ordered_assignments = []
    remaining = student_locations[:]
    current_lat = waypoints[0].location.latitude
    current_lng = waypoints[0].location.longitude

    while remaining:
        nearest_idx = 0
        nearest_dist = float("inf")
        for i, (_, slat, slng) in enumerate(remaining):
            d = _nearest_neighbor_distance(current_lat, current_lng, slat, slng)
            if d < nearest_dist:
                nearest_dist = d
                nearest_idx = i
        nearest = remaining.pop(nearest_idx)
        ordered_assignments.append(nearest[0])
        current_lat, current_lng = nearest[1], nearest[2]

    for order, assignment in enumerate(ordered_assignments):
        assignment.pickup_order = order + 1
        assignment.dropoff_order = order + 1
        closest_wp = min(waypoints, key=lambda w: _nearest_neighbor_distance(
            w.location.latitude, w.location.longitude,
            assignment.student_profile.location.latitude,
            assignment.student_profile.location.longitude,
        ))
        assignment.pickup_waypoint = closest_wp
        assignment.dropoff_waypoint = closest_wp
        assignment.save(update_fields=["pickup_order", "dropoff_order", "pickup_waypoint", "dropoff_waypoint"])


def assign_student_to_route(student_profile, route):
    """Assign a student to a route and auto-sequence."""
    from .models import RouteAssignment
    assignment = RouteAssignment.objects.create(
        student_profile=student_profile,
        route=route,
    )
    auto_sequence_students(route)
    return assignment


def auto_allocate_student_to_best_route(student_profile):
    """Find the best route for a student.
    Uses real driving distance from Google Maps Distance Matrix
    when configured, haversine fallback.
    """
    from .models import Route
    zone = student_profile.zone
    routes = Route.objects.filter(is_active=True)
    if zone:
        routes = routes.filter(zone=zone)
    if not routes.exists():
        routes = Route.objects.filter(is_active=True)

    best_route = None
    best_score = float("inf")

    for route in routes:
        passenger_count = route.student_count()
        if passenger_count >= route.bus.capacity:
            continue

        zone_match = 0 if route.zone == zone else 10
        capacity_penalty = passenger_count

        dist_penalty = 0
        if route.waypoints.exists():
            first_wp = route.waypoints.first()
            dist_penalty = _nearest_neighbor_distance(
                first_wp.location.latitude, first_wp.location.longitude,
                student_profile.location.latitude, student_profile.location.longitude,
            )

        score = zone_match + capacity_penalty * 0.1 + dist_penalty
        if score < best_score:
            best_score = score
            best_route = route

    if best_route:
        return assign_student_to_route(student_profile, best_route)
    return None


def auto_sequence_staff(route):
    waypoints = list(route.waypoints.filter(waypoint_type__in=["pickup", "both"]).order_by("sequence_number"))
    if not waypoints:
        return

    assignments = list(route.staff_assignments.filter(is_active=True))
    if not assignments:
        return

    staff_locations = []
    for a in assignments:
        loc = a.staff_profile.location
        staff_locations.append((a, loc.latitude, loc.longitude))

    ordered_assignments = []
    remaining = staff_locations[:]
    current_lat = waypoints[0].location.latitude
    current_lng = waypoints[0].location.longitude

    while remaining:
        nearest_idx = 0
        nearest_dist = float("inf")
        for i, (_, slat, slng) in enumerate(remaining):
            d = _nearest_neighbor_distance(current_lat, current_lng, slat, slng)
            if d < nearest_dist:
                nearest_dist = d
                nearest_idx = i
        nearest = remaining.pop(nearest_idx)
        ordered_assignments.append(nearest[0])
        current_lat, current_lng = nearest[1], nearest[2]

    for order, assignment in enumerate(ordered_assignments):
        assignment.pickup_order = order + 1
        assignment.dropoff_order = order + 1
        closest_wp = min(waypoints, key=lambda w: _nearest_neighbor_distance(
            w.location.latitude, w.location.longitude,
            assignment.staff_profile.location.latitude,
            assignment.staff_profile.location.longitude,
        ))
        assignment.pickup_waypoint = closest_wp
        assignment.dropoff_waypoint = closest_wp
        assignment.boarding_point = closest_wp.location
        assignment.save(update_fields=["pickup_order", "dropoff_order", "pickup_waypoint", "dropoff_waypoint", "boarding_point"])


def assign_staff_to_route(staff_profile, route):
    from .models import StaffRouteAssignment
    assignment = StaffRouteAssignment.objects.create(
        staff_profile=staff_profile,
        route=route,
    )
    auto_sequence_staff(route)
    return assignment


def auto_allocate_staff_to_best_route(staff_profile):
    from .models import Route
    zone = staff_profile.zone
    routes = Route.objects.filter(is_active=True)
    if zone:
        routes = routes.filter(zone=zone)
    if not routes.exists():
        routes = Route.objects.filter(is_active=True)

    best_route = None
    best_score = float("inf")

    for route in routes:
        passenger_count = route.total_passenger_count()
        if passenger_count >= route.bus.capacity:
            continue

        zone_match = 0 if route.zone == zone else 10
        capacity_penalty = passenger_count

        dist_penalty = 0
        if route.waypoints.exists():
            first_wp = route.waypoints.first()
            dist_penalty = _nearest_neighbor_distance(
                first_wp.location.latitude, first_wp.location.longitude,
                staff_profile.location.latitude, staff_profile.location.longitude,
            )

        score = zone_match + capacity_penalty * 0.1 + dist_penalty
        if score < best_score:
            best_score = score
            best_route = route

    if best_route:
        return assign_staff_to_route(staff_profile, best_route)
    return None


def get_or_create_boarding_logs(route, for_date=None):
    """Ensure boarding logs exist for all assignments on a route for the given date."""
    from .models import RouteAssignment, StaffRouteAssignment, BoardingLog, StaffBoardingLog
    if for_date is None:
        for_date = date.today()

    created = {"students": 0, "staff": 0}

    for assignment in route.assignments.filter(is_active=True):
        _, created_flag = BoardingLog.objects.get_or_create(
            assignment=assignment, date=for_date,
        )
        if created_flag:
            created["students"] += 1

    for assignment in route.staff_assignments.filter(is_active=True):
        _, created_flag = StaffBoardingLog.objects.get_or_create(
            assignment=assignment, date=for_date,
        )
        if created_flag:
            created["staff"] += 1

    return created


def get_boarding_summary(route, for_date=None):
    """Return boarding status summary for a route on a given date."""
    from .models import BoardingLog, StaffBoardingLog
    if for_date is None:
        for_date = date.today()

    student_logs = BoardingLog.objects.filter(
        assignment__route=route, assignment__is_active=True, date=for_date,
    )
    staff_logs = StaffBoardingLog.objects.filter(
        assignment__route=route, assignment__is_active=True, date=for_date,
    )

    def count_by_status(logs, status_field):
        result = {"pending": 0, "boarded": 0, "arrived": 0, "absent": 0}
        for log in logs:
            status = getattr(log, status_field, "pending")
            if status in result:
                result[status] += 1
        return result

    return {
        "date": for_date.isoformat(),
        "student_pickup": count_by_status(student_logs, "pickup_status"),
        "student_dropoff": count_by_status(student_logs, "dropoff_status"),
        "staff_pickup": count_by_status(staff_logs, "pickup_status"),
        "staff_dropoff": count_by_status(staff_logs, "dropoff_status"),
        "total_students": student_logs.count(),
        "total_staff": staff_logs.count(),
    }


def generate_optimized_pickup_route(route):
    """Generate a single optimized pickup route: school → all students + staff → school.

    Uses Google's optimizeWaypointOrder (TSP solver) when configured,
    falls back to greedy nearest-neighbor. Assigns unified pickup/dropoff
    order numbers across both students and staff.
    """
    from .models import RouteAssignment, StaffRouteAssignment
    from apps.core import maps

    end_loc = route.end_location
    if not end_loc:
        return False

    student_assignments = list(
        route.assignments.filter(is_active=True).select_related(
            "student_profile__location",
        )
    )
    staff_assignments = list(
        route.staff_assignments.filter(is_active=True).select_related(
            "staff_profile__location",
        )
    )

    all_entries = []
    stops = []

    for a in student_assignments:
        loc = a.student_profile.location
        all_entries.append(("student", a))
        stops.append(loc)

    for a in staff_assignments:
        loc = a.staff_profile.location
        all_entries.append(("staff", a))
        stops.append(loc)

    if not stops:
        return False

    origin_dest = (end_loc.latitude, end_loc.longitude)
    try:
        optimized_order = maps.get_optimized_route_order(origin_dest, origin_dest, stops)
    except Exception:
        return False

    waypoints = list(route.waypoints.filter(
        waypoint_type__in=["pickup", "both"]
    ).order_by("sequence_number"))

    for order_num, original_idx in enumerate(optimized_order, start=1):
        entry_type, assignment = all_entries[original_idx]
        if entry_type == "student":
            loc = assignment.student_profile.location
        else:
            loc = assignment.staff_profile.location

        assignment.pickup_order = order_num
        assignment.dropoff_order = order_num

        if waypoints:
            closest_wp = min(waypoints, key=lambda w: _nearest_neighbor_distance(
                w.location.latitude, w.location.longitude,
                loc.latitude, loc.longitude,
            ))
            assignment.pickup_waypoint = closest_wp
            assignment.dropoff_waypoint = closest_wp
            update_fields = ["pickup_order", "dropoff_order", "pickup_waypoint", "dropoff_waypoint"]
            if entry_type == "staff":
                assignment.boarding_point = closest_wp.location
                update_fields.append("boarding_point")
        else:
            update_fields = ["pickup_order", "dropoff_order"]

        assignment.save(update_fields=update_fields)

    return True


def toggle_boarding_status(log_id, log_type, status_field, new_status):
    """Toggle boarding status for a student or staff boarding log."""
    from .models import BoardingLog, StaffBoardingLog

    model = BoardingLog if log_type == "student" else StaffBoardingLog
    log = model.objects.select_related(
        "assignment__student_profile__student__user" if log_type == "student" else "assignment__staff_profile__staff__user",
    ).get(pk=log_id)

    setattr(log, status_field, new_status)
    if new_status in ("boarded", "arrived"):
        now = timezone.now()
        if status_field == "pickup_status":
            log.pickup_time = now
        else:
            log.dropoff_time = now
    log.save(update_fields=[status_field, "pickup_time", "dropoff_time"])

    if log_type == "student":
        name = str(log.assignment.student_profile.student)
    else:
        name = str(log.assignment.staff_profile.staff)

    return {"name": name, "status": new_status, "log_id": log.id}
