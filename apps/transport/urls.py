from django.urls import path
from . import views, mobile_views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("routes/", views.route_list, name="route_list"),
    path("routes/<int:route_id>/", views.route_detail, name="route_detail"),
    path("routes/<int:route_id>/manage/", views.route_sequence_manage, name="route_sequence_manage"),
    path("routes/<int:route_id>/optimize/", views.optimize_pickup_route, name="optimize_pickup_route"),
    path("routes/<int:route_id>/geometry/", views.route_geometry_json, name="route_geometry_json"),
    path("routes/<int:route_id>/simulate/", views.route_simulator, name="route_simulator"),
    path("enroll/", views.student_transport_form, name="student_transport_form"),
    path("auto-allocate/<int:student_profile_id>/", views.auto_allocate_student, name="auto_allocate_student"),
    path("staff/", views.staff_boarding_list, name="staff_boarding_list"),
    path("staff/enroll/", views.staff_boarding_form, name="staff_boarding_form"),
    path("staff/auto-allocate/<int:staff_profile_id>/", views.auto_allocate_staff, name="auto_allocate_staff"),
    path("mobile/", mobile_views.mobile_home, name="mobile_home"),
    path("mobile/parent/", mobile_views.mobile_parent, name="mobile_parent"),
    path("mobile/driver/", mobile_views.mobile_driver_route, name="mobile_driver_route"),
    path("mobile/driver/<int:route_id>/", mobile_views.mobile_driver_route_detail, name="mobile_driver_route_detail"),
    path("mobile/coordinator/", mobile_views.mobile_coordinator, name="mobile_coordinator"),
    path("mobile/toggle-boarding/", mobile_views.mobile_toggle_boarding, name="mobile_toggle_boarding"),
]
