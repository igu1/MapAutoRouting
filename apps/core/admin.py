from django.contrib import admin
from .models import Zone, Location


@admin.register(Zone)
class ZoneAdmin(admin.ModelAdmin):
    list_display = ["name", "code", "center_lat", "center_lng", "is_active", "student_count"]
    list_filter = ["is_active"]
    search_fields = ["name", "code"]


@admin.register(Location)
class LocationAdmin(admin.ModelAdmin):
    list_display = ["display_address", "zone", "latitude", "longitude"]
    list_filter = ["zone"]
    search_fields = ["street_name", "building_villa_number", "address_label"]
    autocomplete_fields = ["zone"]
