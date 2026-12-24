import uuid

from django.db import models


class Station(models.Model):
    external_id = models.CharField(max_length=128, unique=True)
    name = models.CharField(max_length=300)
    address = models.CharField(max_length=500, blank=True)
    city = models.CharField(max_length=128)
    state = models.CharField(max_length=2, db_index=True)
    price = models.DecimalField(max_digits=13, decimal_places=8)
    lon = models.FloatField(null=True)
    lat = models.FloatField(null=True)
    precision = models.CharField(max_length=32, default="unresolved", db_index=True)
    source = models.CharField(max_length=128, blank=True)
    updated = models.DateTimeField(auto_now=True)


class Trip(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    key = models.CharField(max_length=64, db_index=True)
    result = models.JSONField()
    geometry = models.JSONField()
    expires = models.DateTimeField(db_index=True)
