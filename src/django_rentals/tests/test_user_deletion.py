from django.contrib import admin
from django.test import RequestFactory, TestCase

from django_rentals.models import RentalListing
from django_rentals.services import cancel_rental_booking, create_rental_booking
from django_rentals.tests.factories import RentalAvailabilityFactory, UserFactory


class UserDeletionTestCase(TestCase):
    """Deleting a user keeps the listings they added and the bookings they made."""

    @classmethod
    def setUpTestData(cls):
        """A guest's booking on a listing that someone else added."""
        cls.listing_creator = UserFactory()
        cls.guest = UserFactory()
        cls.availability = RentalAvailabilityFactory(
            listing__created_by=cls.listing_creator, units_available=4
        )
        cls.listing = cls.availability.listing
        cls.booking = create_rental_booking(
            cls.availability,
            full_name="Ayesha Khan",
            email="ayesha@example.com",
            phone_number="+923001234567",
            start_date=cls.availability.date,
            end_date=cls.availability.date,
            created_by=cls.guest,
        )

    def test_deleting_the_creator_keeps_the_listing_and_its_bookings(self):
        """The listing loses only its creator, and its booking keeps its guest."""
        self.listing_creator.delete()

        self.listing.refresh_from_db()
        self.booking.refresh_from_db()
        self.assertIsNone(self.listing.created_by)
        self.assertEqual(self.booking.created_by, self.guest)

    def test_deleting_the_guest_keeps_the_booking_and_its_unit(self):
        """The booking still holds its unit, and cancelling gives it back once."""
        self.guest.delete()

        self.booking.refresh_from_db()
        self.availability.refresh_from_db()
        self.assertIsNone(self.booking.created_by)
        self.assertEqual(self.booking.email, "ayesha@example.com")
        self.assertEqual(self.availability.units_available, 3)

        cancel_rental_booking(self.booking)
        self.availability.refresh_from_db()
        self.assertEqual(self.availability.units_available, 4)

    def test_the_admin_saves_a_listing_without_a_creator(self):
        """Staff can still edit a listing whose creator was deleted."""
        request = RequestFactory().get("/")
        request.user = UserFactory(is_staff=True, is_superuser=True)
        form_class = admin.site.get_model_admin(RentalListing).get_form(request)
        self.assertFalse(form_class.base_fields["created_by"].required)
