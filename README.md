# Django Rentals

[![PyPI version](https://img.shields.io/pypi/v/django-rentals.svg)](https://pypi.org/project/django-rentals/)
[![Python versions](https://img.shields.io/pypi/pyversions/django-rentals.svg)](https://pypi.org/project/django-rentals/)
[![License](https://img.shields.io/pypi/l/django-rentals.svg)](https://github.com/DestinationPak/django-rentals/blob/main/LICENSE)
[![Unit Tests](https://github.com/DestinationPak/django-rentals/actions/workflows/unit-tests.yml/badge.svg)](https://github.com/DestinationPak/django-rentals/actions/workflows/unit-tests.yml)

A Django app for renting out vehicles and gear: operators, listings, availability and bookings. It gives you the
models, the business rules (prices, unit counts, who can cancel) and the admin.

It ships no API, views or URLs. You build your own pages or endpoints on its services and querysets, so it
fits any API framework, or none.

## Requirements

- Python 3.11 or newer
- Django 4.2 to 5.2

## Installation

```bash
pip install django-rentals
```

Add it to your installed apps:

```python
# settings.py
INSTALLED_APPS = [
    # ...
    "django_rentals",
]
```

Then create the tables:

```bash
python manage.py migrate
```

If your project has its own location or city model, read
[Use your own location model](#use-your-own-location-model) before you run `migrate` for the first time.

## Quick start

Add a jeep that is free for three days, then book it:

```python
from datetime import timedelta

from django.utils.timezone import localdate

from django_rentals.models import RentalAvailability, RentalBooking, RentalListing, RentalOperator
from django_rentals.services import cancel_rental_booking, create_rental_booking

operator = RentalOperator.objects.create(name="Skardu Jeeps", verified=True)
listing = RentalListing.objects.create(name="Prado 4x4", operator=operator, price_per_day=12000)
first_day = localdate() + timedelta(days=30)
days = [
    RentalAvailability.objects.create(
        listing=listing, date=first_day + timedelta(days=offset), units_available=2
    )
    for offset in range(3)
]

booking = create_rental_booking(
    days[0],
    full_name="Ayesha Khan",
    email="ayesha@example.com",
    phone_number="+923001234567",
    start_date=days[0].date,
    end_date=days[2].date,
)
booking.total_price  # 36000: three days, the first and last included

cancel_rental_booking(booking)  # gives the units back
```

Everything can be managed in the Django admin too, which follows the same rules.

## Models

```
RentalOperator                  the business
└── RentalListing               one vehicle or gear kit, with its price per day
    ├── RentalImage
    └── RentalAvailability      one date: its price and the units left
        └── RentalBooking       a booking from a start date to an end date
```

## Business rules

Change bookings through `django_rentals.services`, so the unit count stays correct:

| Service | What it does |
|---|---|
| `create_rental_booking(availability, ...)` | Books one unit on every day of the range and sets the price. Refuses the range when any day is past, closed or full |
| `cancel_rental_booking(booking)` | Cancels a pending or unpaid booking and gives the units back. Staff tools can pass `check_cancellable=False` to cancel a confirmed one |
| `delete_rental_booking(booking)` | Deletes a booking, giving the units back unless it was cancelled |
| `take_booking_units(booking)` | Counts a booking you saved without `create_rental_booking()` |

They lock the rows they change, so two people can't both take the last unit. A broken rule raises Django's
`ValidationError`, keyed by field where there is one.

Read through the querysets:

| Query | What it returns |
|---|---|
| `RentalListing.objects.published()` | Published, active listings of a verified operator |
| `RentalAvailability.objects.bookable()` | Dates from today with a unit left, on published listings |
| `RentalAvailability.objects.open()` | The same, whether or not a unit is left |
| `RentalBooking.objects.matching_guest(number, email=...)` | A guest's booking, by its number and their email |

`matching_guest` never matches on the number alone, so nobody can open a booking by guessing it.

## Users and who manages what

Every link to a user goes to your project's own user model, through Django's `AUTH_USER_MODEL`. There is
nothing extra to set. Pass `created_by=user` to `create_rental_booking()`
to record who it was, and leave it out for a guest.

`RentalOperator` is the business. It has no login, and the package doesn't decide who may manage it. Link it to your
users in your own project, for example:

```python
# myapp/models.py
from django.conf import settings
from django.db import models


class RentalOperatorMember(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    operator = models.ForeignKey("django_rentals.RentalOperator", on_delete=models.CASCADE)
```

### When a user is deleted

| What they are linked to | What happens |
|---|---|
| A listing they added | Kept, and its `created_by` becomes empty |
| A booking they made | Kept with its units, and its `created_by` becomes empty |

So `created_by` can be empty. Check for that before you read from it, for example
`listing.created_by.username`.

A booking still holds the guest's name, email and phone number after their account is gone, as the record of the
business that took it. If your privacy rules ask for more, clear them before you delete the user:

```python
RentalBooking.objects.filter(created_by=user).update(
    full_name="Deleted guest", email="", phone_number="", message=None
)
user.delete()
```

## Use your own location model

`Location` can be replaced with a model from your project:

```python
# settings.py
DJANGO_RENTALS_LOCATION_MODEL = "myapp.City"
```

Set it **before your first `migrate`**, as with `AUTH_USER_MODEL`. [Custom locations](https://github.com/DestinationPak/django-rentals/blob/main/docs/usage/custom-locations.md)
explains how to build or adapt the model.

## Demo data

To try the app with random listings, on a development database:

```bash
pip install faker
python manage.py generate_rentals --batch_size=20
```

## Documentation

- [Custom locations](https://github.com/DestinationPak/django-rentals/blob/main/docs/usage/custom-locations.md): use your own location model
- [Architecture](https://github.com/DestinationPak/django-rentals/blob/main/docs/development/architecture.md): the models and rules in detail
- [Changelog](https://github.com/DestinationPak/django-rentals/blob/main/CHANGELOG.md): what changed in each version, and what to check when you upgrade

## Related packages

- [django-trips](https://github.com/DestinationPak/django-trips): trips, departures and bookings
- [django-hotels](https://github.com/DestinationPak/django-hotels): hotels, rooms and bookings

All three are used by [DestinationPak](https://destinationpak.com), a platform for exploring and booking
travel in Pakistan. They don't depend on each other.

## Contributing

Bug reports, ideas and pull requests are welcome. [CONTRIBUTING.md](https://github.com/DestinationPak/django-rentals/blob/main/CONTRIBUTING.md) explains how to
set up the project and open a pull request. Everyone taking part follows the
[Code of Conduct](https://github.com/DestinationPak/django-rentals/blob/main/CODE_OF_CONDUCT.md).

Found a security problem? Please don't open a public issue. Follow [SECURITY.md](https://github.com/DestinationPak/django-rentals/blob/main/SECURITY.md) instead.

## License

[MIT](https://github.com/DestinationPak/django-rentals/blob/main/LICENSE)
