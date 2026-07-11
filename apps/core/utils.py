from math import radians, sin, cos, sqrt, atan2


def haversine_distance(lat1, lng1, lat2, lng2):
    """Return distance in km between two GPS coordinates."""
    R = 6371.0
    dlat = radians(lat2 - lat1)
    dlng = radians(lng2 - lng1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlng / 2) ** 2
    c = 2 * atan2(sqrt(a), sqrt(1 - a))
    return R * c


def estimate_travel_time_minutes(distance_km, avg_speed_kmh=35):
    """Estimate travel time in minutes given distance and average speed."""
    if distance_km <= 0:
        return 1
    return round((distance_km / avg_speed_kmh) * 60, 1)


def format_duration(total_minutes):
    """Format total minutes to display string."""
    hours = int(total_minutes // 60)
    minutes = int(total_minutes % 60)
    parts = []
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    return " ".join(parts) if parts else "0m"
