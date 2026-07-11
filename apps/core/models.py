from django.db import models


class Zone(models.Model):
    name = models.CharField(max_length=100, unique=True)
    code = models.CharField(max_length=10, unique=True)
    center_lat = models.FloatField(help_text="Latitude of zone center")
    center_lng = models.FloatField(help_text="Longitude of zone center")
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Zone"
        verbose_name_plural = "Zones"

    def __str__(self):
        return f"{self.name} ({self.code})"

    def student_count(self):
        from apps.transport.models import StudentTransportProfile
        return StudentTransportProfile.objects.filter(zone=self, is_active=True).count()


class Location(models.Model):
    zone = models.ForeignKey(Zone, on_delete=models.CASCADE, related_name="locations")
    street_name = models.CharField(max_length=200)
    street_number = models.CharField(max_length=50, blank=True)
    building_villa_number = models.CharField(max_length=100, blank=True)
    latitude = models.FloatField()
    longitude = models.FloatField()
    address_label = models.CharField(max_length=300, blank=True, help_text="Human-readable address")

    class Meta:
        ordering = ["zone__name", "street_name"]

    def __str__(self):
        return self.display_address

    @property
    def display_address(self):
        if self.address_label:
            return self.address_label
        parts = []
        if self.building_villa_number:
            parts.append(self.building_villa_number)
        if self.street_number:
            parts.append(f"No.{self.street_number}")
        if self.street_name:
            parts.append(self.street_name)
        return ", ".join(parts) if parts else f"Location #{self.pk}"

    def save(self, *args, **kwargs):
        if not self.address_label:
            self.address_label = self.display_address
        super().save(*args, **kwargs)
