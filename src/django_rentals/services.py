"""Business rules for rental bookings, independent of any API layer."""

from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F

from django_rentals.choices import RentalBookingStatus
from django_rentals.models import RentalAvailability, RentalBooking

DATES_OUT_OF_ORDER = "end_date must be on or after start_date."
AVAILABILITY_NOT_START_DATE = "The availability must be for start_date."
NOT_AVAILABLE_ON = "Not available on: {dates}."
ALREADY_CANCELLED = "Booking is already cancelled."
CANNOT_BE_CANCELLED = "Booking cannot be cancelled."


def validate_rental_dates(start_date, end_date):
    """Raise a ValidationError when the range ends before it starts."""
    if end_date < start_date:
        raise ValidationError(DATES_OUT_OF_ORDER)


def _validate_first_day(availability, start_date, end_date):
    """Raise unless the dates are in order and `availability` is for the first."""
    validate_rental_dates(start_date, end_date)
    if availability.date != start_date:
        raise ValidationError({"availability": AVAILABILITY_NOT_START_DATE})


def _days(start_date, end_date):
    return [
        start_date + timedelta(days=offset)
        for offset in range((end_date - start_date).days + 1)
    ]


def _first_row_per_day(rows):
    by_day = {}
    for row in rows:
        by_day.setdefault(row.date, row)
    return by_day


def _lock_one_row_per_day(rows, listing_id, start_date, end_date):
    """
    Lock one row with a unit left for each day, both ends included.

    `rows` is the queryset to pick them from. Raises a ValidationError
    naming the days that have none.
    """
    found = _first_row_per_day(
        rows.select_for_update()
        .filter(
            listing_id=listing_id,
            date__range=(start_date, end_date),
            units_available__gte=1,
        )
        .order_by("date", "pk")
    )
    missing = [day for day in _days(start_date, end_date) if day not in found]
    if missing:
        dates = ", ".join(day.isoformat() for day in missing)
        raise ValidationError({"availability": NOT_AVAILABLE_ON.format(dates=dates)})
    return found.values()


def _take_units(rows):
    """Take one unit off each of the locked rows."""
    RentalAvailability.objects.filter(pk__in=[row.pk for row in rows]).update(
        units_available=F("units_available") - 1
    )


def create_rental_booking(  # pylint:disable=too-many-arguments
    availability,
    *,
    full_name,
    email,
    phone_number,
    start_date,
    end_date,
    message=None,
    created_by=None,
):
    """
    Book a listing from `start_date` to `end_date`, both days included.

    `availability` is the listing's row for `start_date`. Every day in the
    range needs an open availability row (not past, on a published
    listing) with a unit left, and each of those rows gives up one unit.
    The rows are locked while this happens, so two bookings can't both
    take the last unit on a day. Raises a ValidationError, keyed by
    `availability` for the day checks. Prices the booking at
    `availability`'s per-day price times the number of days.
    """
    _validate_first_day(availability, start_date, end_date)
    day_count = len(_days(start_date, end_date))

    with transaction.atomic():
        rows_with_a_unit = _lock_one_row_per_day(
            RentalAvailability.objects.open(),
            availability.listing_id,
            start_date,
            end_date,
        )
        booking = RentalBooking.objects.create(
            availability=availability,
            full_name=full_name,
            email=email,
            phone_number=phone_number,
            start_date=start_date,
            end_date=end_date,
            message=message,
            created_by=created_by,
            total_price=availability.effective_price_per_day * day_count,
        )
        _take_units(rows_with_a_unit)

    return booking


def lock_rows_with_a_unit(availability, start_date, end_date):
    """
    Lock a unit on each day of a booking staff add, open for guests or not.

    Raises a ValidationError when the dates are out of order, `availability`
    isn't for the first day, or a day has no unit left.
    """
    _validate_first_day(availability, start_date, end_date)
    return _lock_one_row_per_day(
        RentalAvailability.objects.all(), availability.listing_id, start_date, end_date
    )


@transaction.atomic
def take_booking_units(booking):
    """
    Take the units of a booking saved without `create_rental_booking()`.

    Call it once, right after the booking is first saved and in the same
    transaction, so a refused booking isn't kept. A booking saved as
    cancelled takes none. Raises a ValidationError when a day has none left.
    """
    if RentalBookingStatus.is_cancelled(booking.status):
        return

    _take_units(
        lock_rows_with_a_unit(booking.availability, booking.start_date, booking.end_date)
    )


def _give_units_back(booking):
    """Give one unit back on each day the booking covers."""
    released = _first_row_per_day(
        RentalAvailability.objects.select_for_update()
        .filter(
            listing_id=booking.availability.listing_id,
            date__range=(booking.start_date, booking.end_date),
        )
        .order_by("date", "pk")
    )
    RentalAvailability.objects.filter(
        pk__in=[row.pk for row in released.values()]
    ).update(units_available=F("units_available") + 1)


def _lock_booking(booking):
    """
    Lock a booking's row and return it as it is now.

    The caller's copy may be older than the row: another request may have
    cancelled or confirmed the booking since it was loaded.
    """
    return RentalBooking.objects.select_for_update().get(pk=booking.pk)


@transaction.atomic
def cancel_rental_booking(booking, *, check_cancellable=True):
    """
    Cancel `booking` and give one unit back on each day it covered.

    Raises a ValidationError when the booking is already cancelled, or when
    `check_cancellable` is set and its status no longer allows a guest or
    operator to cancel. Staff tools pass `check_cancellable=False` to cancel
    a confirmed booking too.

    The status is checked on the locked row, so of several requests at once
    only one cancels. Unsaved changes on `booking` are not saved.
    """
    locked_booking = _lock_booking(booking)
    if RentalBookingStatus.is_cancelled(locked_booking.status):
        raise ValidationError(ALREADY_CANCELLED)
    if check_cancellable and not locked_booking.can_be_cancelled():
        raise ValidationError(CANNOT_BE_CANCELLED)

    locked_booking.cancel()
    _give_units_back(locked_booking)

    for field in ("status", "updated_at"):
        setattr(booking, field, getattr(locked_booking, field))
    return booking


@transaction.atomic
def delete_rental_booking(booking):
    """Delete `booking`, first giving its units back unless it was cancelled."""
    locked_booking = _lock_booking(booking)
    if not RentalBookingStatus.is_cancelled(locked_booking.status):
        _give_units_back(locked_booking)
    booking.delete()
