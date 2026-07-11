from django.contrib import admin
from .models import StudentProfile, StaffProfile, DriverProfile


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = ["student_id", "user", "grade", "section"]
    search_fields = ["student_id", "user__username", "user__first_name", "user__last_name"]


@admin.register(StaffProfile)
class StaffProfileAdmin(admin.ModelAdmin):
    list_display = ["staff_id", "user", "department", "designation"]
    search_fields = ["staff_id", "user__username", "department"]


@admin.register(DriverProfile)
class DriverProfileAdmin(admin.ModelAdmin):
    list_display = ["user", "license_no", "phone"]
    search_fields = ["license_no", "user__username"]
