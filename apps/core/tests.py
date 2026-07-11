from django.test import TestCase
from apps.core.utils import haversine_distance, estimate_travel_time_minutes, format_duration
from apps.core import maps


class HaversineDistanceTests(TestCase):
    def test_same_point(self):
        dist = haversine_distance(25.2867, 51.5333, 25.2867, 51.5333)
        self.assertAlmostEqual(dist, 0.0, places=5)

    def test_doha_to_west_bay(self):
        dist = haversine_distance(25.2867, 51.5333, 25.3274, 51.5334)
        self.assertAlmostEqual(dist, 4.53, places=1)

    def test_known_distance(self):
        dist = haversine_distance(25.2854, 51.5310, 25.2919, 51.4248)
        self.assertAlmostEqual(dist, 10.70, places=1)

    def test_negative_coordinates(self):
        dist = haversine_distance(-33.86, 151.20, -33.87, 151.21)
        self.assertGreater(dist, 0)


class EstimateTravelTimeTests(TestCase):
    def test_zero_distance(self):
        time = estimate_travel_time_minutes(0)
        self.assertEqual(time, 1)

    def test_negative_distance(self):
        time = estimate_travel_time_minutes(-5)
        self.assertEqual(time, 1)

    def test_ten_km_at_35_kmh(self):
        time = estimate_travel_time_minutes(10, avg_speed_kmh=35)
        self.assertAlmostEqual(time, 17.1, places=1)

    def test_five_km_at_50_kmh(self):
        time = estimate_travel_time_minutes(5, avg_speed_kmh=50)
        self.assertAlmostEqual(time, 6.0, places=1)


class FormatDurationTests(TestCase):
    def test_zero_minutes(self):
        self.assertEqual(format_duration(0), "0m")

    def test_only_minutes(self):
        self.assertEqual(format_duration(45), "45m")

    def test_hours_and_minutes(self):
        self.assertEqual(format_duration(135), "2h 15m")

    def test_exact_hour(self):
        self.assertEqual(format_duration(60), "1h")

    def test_large_duration(self):
        self.assertEqual(format_duration(150), "2h 30m")


class PolylineDecoderTests(TestCase):
    def test_decode_known_polyline(self):
        # Encoded polyline for a small triangle
        encoded = "_p~iF~ps|U_ulLnnqC_mqNvxq`@"
        points = maps._decode_polyline(encoded)
        expected = [
            (38.5, -120.2),
            (40.7, -120.95),
            (43.252, -126.453),
        ]
        self.assertEqual(len(points), 3)
        for (lat, lng), (e_lat, e_lng) in zip(points, expected):
            self.assertAlmostEqual(lat, e_lat, places=3)
            self.assertAlmostEqual(lng, e_lng, places=3)

    def test_decode_empty(self):
        self.assertEqual(maps._decode_polyline(""), [])
