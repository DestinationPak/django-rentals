from datetime import timedelta
from unittest import mock

from django.core.exceptions import ValidationError
from django.db.models import QuerySet
from django.test import TestCase
from django.utils.timezone import localdate

from django_rentals.choices import RentalBookingStatus, RentalListingStatus
from django_rentals.models import RentalAvailability, RentalBooking, RentalListing
from django_rentals.services import (
    ALREADY_CANCELLED,
    AVAILABILITY_NOT_START_DATE,
    CANNOT_BE_CANCELLED,
    cancel_rental_booking,
    create_rental_booking,
    delete_rental_booking,
)
from django_rentals.tests.factories import (
    RentalAvailabilityFactory,
    RentalBookingFactory,
    RentalListingFactory,
    UserFactory,
)

START = localdate() + timedelta(days=30)


def make_days(days=3, units=1, listing_price=4000, **kwargs):
    """One availability row per day from START, on one new listing."""
    listing = RentalListingFactory(price_per_day=listing_price)
    return [
        RentalAvailabilityFactory(
            listing=listing, date=START + timedelta(days=offset), units_available=units, **kwargs
        )
        for offset in range(days)
    ]


class CreateRentalBookingTestCase(TestCase):
    def setUp(self):
        super().setUp()
        self.guest = {
            "full_name": "Foo Bar",
            "email": "foo@bar.com",
            "phone_number": "+923331234567",
        }

    def book(self, availability, **kwargs):
        dates = {"start_date": START, "end_date": START + timedelta(days=2)}
        return create_rental_booking(availability, **{**self.guest, **dates, **kwargs})

    def units_left(self, rows):
        return list(
            RentalAvailability.objects.filter(pk__in=[row.pk for row in rows])
            .order_by("date")
            .values_list("units_available", flat=True)
        )

    def test_prices_every_day_in_the_range_inclusive(self):
        rows = make_days(price_per_day=None)

        booking = self.book(rows[0])

        self.assertEqual(booking.total_price, 12000)

    def test_a_date_price_overrides_the_listing_price(self):
        rows = make_days(price_per_day=5000)

        booking = self.book(rows[0])

        self.assertEqual(booking.total_price, 15000)

    def test_a_single_day_counts_as_one_day(self):
        rows = make_days(days=1, price_per_day=None)

        booking = self.book(rows[0], end_date=START)

        self.assertEqual(booking.total_price, 4000)

    def test_rejects_a_range_that_ends_before_it_starts(self):
        rows = make_days()

        with self.assertRaisesMessage(ValidationError, "end_date must be on or after start_date."):
            self.book(rows[0], end_date=START - timedelta(days=1))

    def test_records_who_booked(self):
        user = UserFactory()

        booking = self.book(make_days()[0], created_by=user)

        self.assertEqual(booking.created_by, user)

    def test_takes_one_unit_off_every_day_in_the_range(self):
        rows = make_days(days=4, units=2)

        self.book(rows[0])

        self.assertEqual(self.units_left(rows), [1, 1, 1, 2])

    def test_rejects_an_availability_that_is_not_the_start_date(self):
        rows = make_days()

        with self.assertRaises(ValidationError) as ctx:
            self.book(rows[1])

        self.assertEqual(ctx.exception.message_dict, {"availability": [AVAILABILITY_NOT_START_DATE]})

    def test_rejects_a_range_with_a_sold_out_day(self):
        rows = make_days()
        RentalAvailability.objects.filter(pk=rows[1].pk).update(units_available=0)

        with self.assertRaises(ValidationError) as ctx:
            self.book(rows[0])

        self.assertEqual(ctx.exception.message_dict, {"availability": [f"Not available on: {(START + timedelta(days=1)).isoformat()}."]})
        self.assertEqual(RentalBooking.objects.count(), 0)
        self.assertEqual(self.units_left(rows), [1, 0, 1])

    def test_rejects_a_range_with_a_day_that_has_no_availability(self):
        rows = make_days(days=2)

        with self.assertRaises(ValidationError) as ctx:
            self.book(rows[0])

        self.assertEqual(ctx.exception.message_dict, {"availability": [f"Not available on: {(START + timedelta(days=2)).isoformat()}."]})

    def test_ignores_other_listings_on_the_same_days(self):
        rows = make_days(days=1)
        make_days(days=3)

        with self.assertRaises(ValidationError):
            self.book(rows[0])

    def test_the_last_unit_can_only_be_booked_once(self):
        rows = make_days()
        self.book(rows[0])

        with self.assertRaises(ValidationError):
            self.book(rows[0])

        self.assertEqual(RentalBooking.objects.count(), 1)


    def test_rejects_a_past_start_date(self):
        past = localdate() - timedelta(days=2)
        listing = RentalListingFactory()
        rows = [
            RentalAvailabilityFactory(listing=listing, date=past + timedelta(days=offset), units_available=1)
            for offset in range(2)
        ]

        with self.assertRaises(ValidationError) as ctx:
            self.book(rows[0], start_date=past, end_date=past + timedelta(days=1))

        self.assertIn("availability", ctx.exception.message_dict)
        self.assertFalse(RentalBooking.objects.exists())

    def test_rejects_an_unpublished_listing(self):
        rows = make_days()
        RentalListing.objects.filter(pk=rows[0].listing_id).update(status=RentalListingStatus.DRAFT)

        with self.assertRaises(ValidationError):
            self.book(rows[0])

        self.assertEqual(self.units_left(rows), [1, 1, 1])


class CancelRentalBookingTestCase(TestCase):
    def test_cancels_and_gives_a_unit_back_on_each_day(self):
        rows = make_days(days=4, units=0)
        booking = RentalBookingFactory(availability=rows[0], start_date=START, end_date=START + timedelta(days=2))

        cancel_rental_booking(booking)

        booking.refresh_from_db()
        self.assertEqual(booking.status, RentalBookingStatus.CANCELLED)
        self.assertEqual(
            list(RentalAvailability.objects.order_by("date").values_list("units_available", flat=True)),
            [1, 1, 1, 0],
        )

    def test_rejects_an_already_cancelled_booking(self):
        rows = make_days(units=0)
        booking = RentalBookingFactory(availability=rows[0], status=RentalBookingStatus.CANCELLED)

        with self.assertRaisesMessage(ValidationError, ALREADY_CANCELLED):
            cancel_rental_booking(booking)

        self.assertFalse(RentalAvailability.objects.filter(units_available__gt=0).exists())

    def test_rejects_a_confirmed_booking(self):
        booking = RentalBookingFactory(status=RentalBookingStatus.CONFIRMED)

        with self.assertRaisesMessage(ValidationError, CANNOT_BE_CANCELLED):
            cancel_rental_booking(booking)


class ChangedRentalBookingTestCase(TestCase):
    """Cancelling or deleting from a copy loaded before another request's change."""

    def make_booking(self, **kwargs):
        """A booking for three days that have no units left."""
        rows = make_days(units=0)
        return RentalBookingFactory(
            availability=rows[0], start_date=START, end_date=START + timedelta(days=2), **kwargs
        )

    def stock(self, booking):
        """Units left on each day of the booking's listing."""
        rows = RentalAvailability.objects.filter(listing_id=booking.availability.listing_id)
        return list(rows.order_by("date").values_list("units_available", flat=True))

    def test_a_copy_loaded_before_another_cancel_changes_nothing(self):
        booking = self.make_booking()
        older_copy = RentalBooking.objects.get(pk=booking.pk)
        cancel_rental_booking(booking)

        with self.assertRaisesMessage(ValidationError, ALREADY_CANCELLED):
            cancel_rental_booking(older_copy)

        self.assertEqual(self.stock(booking), [1, 1, 1])

    def test_a_copy_loaded_before_a_confirm_is_rejected(self):
        booking = self.make_booking()
        older_copy = RentalBooking.objects.get(pk=booking.pk)
        RentalBooking.objects.filter(pk=booking.pk).update(status=RentalBookingStatus.CONFIRMED)

        with self.assertRaisesMessage(ValidationError, CANNOT_BE_CANCELLED):
            cancel_rental_booking(older_copy)

        booking.refresh_from_db()
        self.assertEqual(booking.status, RentalBookingStatus.CONFIRMED)
        self.assertEqual(self.stock(booking), [0, 0, 0])

    def test_deleting_an_older_copy_of_a_cancelled_booking_gives_nothing_back(self):
        booking = self.make_booking()
        older_copy = RentalBooking.objects.get(pk=booking.pk)
        cancel_rental_booking(booking)

        delete_rental_booking(older_copy)

        self.assertFalse(RentalBooking.objects.filter(pk=booking.pk).exists())
        self.assertEqual(self.stock(booking), [1, 1, 1])

    def test_cancelling_updates_the_callers_copy(self):
        booking = self.make_booking()

        cancel_rental_booking(booking)

        saved = RentalBooking.objects.get(pk=booking.pk)
        self.assertEqual(booking.status, RentalBookingStatus.CANCELLED)
        self.assertEqual(booking.updated_at, saved.updated_at)

    def test_every_change_locks_the_booking_first(self):
        original = QuerySet.select_for_update
        for change_booking in (cancel_rental_booking, delete_rental_booking):
            with self.subTest(service=change_booking.__name__):
                booking = self.make_booking()
                with mock.patch.object(
                    QuerySet, "select_for_update", autospec=True, side_effect=original
                ) as select_for_update:
                    change_booking(booking)
                self.assertIs(select_for_update.call_args_list[0].args[0].model, RentalBooking)
