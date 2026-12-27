# Custom locations

`RentalListing.location` points to `django_rentals.Location`, a small model with `name`, `slug`, `lat` and `lng`. If your project already has a location or city
model, use that one instead, so the same places aren't stored twice.

## Settings

Both are optional.

| Setting | Default | What it does |
|---|---|---|
| `DJANGO_RENTALS_LOCATION_MODEL` | `"django_rentals.Location"` | The model used for locations, as `"app_label.ModelName"` |
| `DJANGO_RENTALS_LOCATION_ADAPTER` | `"django_rentals.location_adapter.LocationAdapter"` | The class that reads a location's fields |

**Set the model before your first `migrate`.** Like `AUTH_USER_MODEL`, it decides which table the foreign keys
point to. Changing it later doesn't move existing rows: you would have to write that data migration yourself.

## Build a new model

Inherit `AbstractLocation`. It already has every field and method the package reads, so no adapter is needed:

```python
# myapp/models.py
from django.db import models
from django_rentals.models import AbstractLocation


class City(AbstractLocation):
    country_code = models.CharField(max_length=2, default="PK")
```

```python
# settings.py
DJANGO_RENTALS_LOCATION_MODEL = "myapp.City"
```

## Use a model you already have

Its field names don't have to match. Write an adapter for the ones that differ:

```python
# myapp/locations.py
from django_rentals.location_adapter import LocationAdapter


class CityAdapter(LocationAdapter):
    def get_name(self, location):
        return location.title

    def get_lat(self, location):
        return location.latitude
```

```python
# settings.py
DJANGO_RENTALS_LOCATION_MODEL = "myapp.City"
DJANGO_RENTALS_LOCATION_ADAPTER = "myapp.locations.CityAdapter"
```

The methods you can override are `get_name`, `get_slug`, `get_lat` and `get_lng`.

In your own code, read a location through the adapter too, so it works with any model:

```python
from django_rentals.location_adapter import get_location_adapter

name = get_location_adapter().get_name(listing.location)
```
