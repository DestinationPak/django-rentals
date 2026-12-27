# Changelog

All notable changes to this project are documented here. Format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

## [1.5.0] - 2026-12-27

### Changed
- Deleting a user keeps the listings they added and the bookings they made, and
  empties `created_by` on them. Before, it deleted those listings with everyone's
  bookings on them, and the user's own bookings without giving their units
  back. Needs a migration.
- **Check when upgrading:** `RentalListing.created_by` can now be empty, so code such as
  `listing.created_by.username` must allow for `None`. To delete a user's listings
  or bookings with them, as before, delete those first.

### Documentation
- Rewrote the README around installing and using the package, and moved the
  longer parts to `docs/usage/`.

## [1.4.0] - 2026-12-26

### Added
- `services.take_booking_units(booking)`, which takes the units of a booking saved
  without `create_rental_booking()`. Call it in the transaction that saves it.

### Fixed
- A booking added in the admin now takes its units. Before, it took none, yet
  cancelling or deleting it gave one back, so the count grew. Adding one is
  refused when a day has none left: raise the count first. Bookings
  already added this way are not corrected.
- `services.cancel_rental_booking()` and `services.delete_rental_booking()` lock
  the booking and read its status again before acting. Before, several
  requests at once each gave the units back, and a cancel could overwrite a
  booking that had just been confirmed.
- The admin's booking and availability pages lock the row before saving it.
  Two staff cancelling a booking at once gave its units back twice, and an
  edit saved as a booking was cancelled could undo the cancel.
- Saving an availability in the admin keeps the current `units_available`
  unless someone edited it. Before, it put back the count the page was
  opened with, losing any booking or cancel made since.

### Changed
- Cancelling saves a freshly loaded booking, so `post_save` receivers no
  longer get the object passed in, and it takes one more query. Deleting
  takes one more too.
- The admin refuses a new booking whose availability isn't for its first day,
  or with a day that has no availability at all.
- Cancelling or deleting a booking that is already deleted raises
  `RentalBooking.DoesNotExist`.

## [1.3.0] - 2026-09-25

### Added
- A `check_cancellable` keyword on the cancel service. Staff tools pass
  `cancel_rental_booking(..., check_cancellable=False)` to cancel a booking in any live status, not only one a guest
  could still cancel.
- `delete_rental_booking()`: deletes a booking, first giving its units back unless it was
  already cancelled.

### Fixed
- The admin changed a booking's status or deleted it without touching
  capacity, so units were lost for good. Cancelling or deleting in the
  admin (including the bulk delete action) now goes through the services,
  a cancelled booking can't be reopened, and `availability`, `start_date` and `end_date` are read-only on an
  existing booking.

## [1.2.0] - 2026-09-25

### Added
- `RentalAvailability.objects.open()`: dates a guest may book, whether or
  not units are left (today onwards, on a published listing).

### Fixed
- `bookable()` included past dates; it is now `open()` with a unit left.
- `create_rental_booking()` accepted past dates and unpublished listings.
  Every day in the range must now be an `open()` date with a unit left.

## [1.1.0] - 2026-09-25

### Added
- `django_rentals.services.cancel_rental_booking()`: cancels a booking
  that can still be cancelled and gives one unit back on each day it
  covered. Raises `ValidationError` otherwise.

### Changed
- `create_rental_booking()` now checks availability. `availability` must
  be the listing's row for `start_date`, every day in the range needs a
  row with a unit left, and each of those rows gives up one unit, under a
  row lock. Raises `ValidationError({"availability": ...})` when the row
  isn't the start date's or a day is missing or sold out. Cancel through
  `cancel_rental_booking()` rather than `RentalBooking.cancel()`, which
  only changes the status.

## [1.0.0] - 2026-09-25

The package now ships the rentals domain only: models, querysets,
services, admin and migrations. Build your own API on
`django_rentals.services` and the model querysets (see the README's
"Business rules"). Pin `django-rentals<1` to keep the old API.

### Removed
- `django_rentals.api`: every view, serializer and filter, deprecated since
  0.4.0.
- `django_rentals.urls`, so the package no longer mounts any URLs.
- The `djangorestframework`, `django-filter` and `drf-spectacular`
  dependencies.

## [0.4.0] - 2026-09-25

### Added
- `django_rentals.services.create_rental_booking()` and
  `validate_rental_dates()`, the booking rules that used to live only in
  `RentalBookingCreateSerializer`: the range must not end before it
  starts, and the booking is priced at the availability's per-day price
  times the days, inclusive. It doesn't check or reduce
  `units_available` yet.
- `RentalListing.objects.published()`, `RentalAvailability.objects
  .bookable()` and `RentalBooking.objects.matching_guest(number,
  email=...)` (the guest lookup, never on `number` alone). The API views
  and serializer call these, so API behaviour is unchanged.

### Deprecated
- `django_rentals.api` and `django_rentals.urls`. Importing
  `django_rentals.api` now emits a `DeprecationWarning`. Both are removed
  in 1.0.0, which ships the domain only; build your own API on
  `django_rentals.services` and the querysets.

### Changed
- The package description now calls it a Django app rather than a REST
  API.
- Dropped the `djangorestframework` dependency ceiling entirely
  (`>=3.16,<3.19` to `>=3.16`), for consistency with django-trips and
  django-hotels: DRF has no known-breaking major version to guard
  against right now, so a floor is enough, and an unnecessary ceiling
  in a library forces every consumer's resolver to match it, causing
  conflicts for anyone using two of this package's siblings together.
- Dropped the `django-filter` ceiling entirely (`>=23.2,<26.2` to
  `>=23.2`). `django-filter` uses CalVer (23.x/24.x/25.x/26.x, no
  semver breaking-major signal), so the ceiling wasn't protecting
  against anything specific and would have started blocking upgrades
  the moment `26.2` shipped.

## [0.3.1] - 2026-08-29

### Changed
- Migrated packaging from `setup.py`/`setup.cfg`/`MANIFEST.in` to a single
  `pyproject.toml` (PEP 621), and moved the importable app to `src/
  django_rentals/` (the throwaway dev project shell is now `devsite/`,
  renamed from `django-rentals/` to stop the two from being confused with
  each other or with the published package).
- `__version__` is now derived from the git tag at build time via
  `setuptools-scm`, instead of being a hand-maintained string in
  `__init__.py` that the release workflow patched with `sed`. The release
  workflow now fails outright if the tag doesn't match the version
  setuptools-scm computes, rather than silently patching around a mismatch.
- Runtime and dev dependencies are declared once, in `pyproject.toml`
  (`[project.dependencies]` / `[project.optional-dependencies] dev`/`docs`)
  - `requirements.txt`/`requirements-dev.txt` are gone, and CI/Docker both
    install via `pip install -e ".[dev]"` instead. Dropped `ddt` from the
    dev dependency list - nothing in the test suite imports it.
- `.dockerignore` was leftover Node/JS cookiecutter boilerplate
  (`node_modules`, `.eslintrc.json`, `.npmignore`, `commitlint.config.js`)
  that also excluded `README.md`/`LICENSE` from the build context - broken
  now that `pyproject.toml` needs both present to build package metadata.
  Replaced with a Python-appropriate ignore list.

### Fixed
- The `Quality` CI workflow's pylint step (`python -m run_lint.py`) was
  invalid syntax - `-m` takes a module name, not a filename, so it raised
  `ModuleNotFoundError` on every run and pylint never actually executed.
- `run_lint.py` was passing all of its pylint flags as one joined string
  instead of separate list items, so `--load-plugins pylint_django` and
  `--django-settings-module` were silently never applied - Django-specific
  lint checks have never actually been active.
- `.pylintrc` set `suggestion-mode`, an option pylint 4.x removed; every
  lint run errored on an unrecognized option.
- `[tool.setuptools.packages.find]`'s `exclude` alone doesn't stop
  PEP 621's default `include-package-data = true` (combined with
  setuptools-scm's git-file-finder) from sweeping every git-tracked file
  under a found package's directory tree into the wheel as package data -
  `django_rentals.api.tests` (this package's own internal API test suite,
  not documented as consumer-facing) would otherwise leak into the built
  wheel despite being listed under `exclude`. `include-package-data` is
  now explicitly disabled; `django_rentals.tests` (the factories module,
  which *is* documented as consumer-facing) still ships as intended.
- Removed the `Makefile`'s `publish.test`/`publish.prod` targets - a
  second, local release path that both duplicated `release.yaml`'s CI
  pipeline via a deprecated `setup.py sdist bdist_wheel` invocation and
  bypassed its version-gate and PyPI Trusted Publishing (OIDC) entirely in
  favor of a locally-stored token. It also predated the `src/` layout
  migration and would have deleted the real package (`rm -rf
  src/django_rentals`) if run today.

### Added
- `pyproject.toml`'s `docs` extra (`sphinx`, `myst-parser`, `furo`) and a
  `docs/` Sphinx scaffold, publishable to Read the Docs.
- `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md` (Contributor Covenant), and
  `SECURITY.md` (vulnerability disclosure process).
- A `Development Status :: 3 - Alpha` classifier - previously absent
  entirely, despite being one of the most visible fields on a package's
  PyPI page.

## [0.3.0] - 2026-08-29

### Added
- `AbstractLocation`, split out of `Location` so a consumer building a
  brand-new custom Location model can inherit it directly instead of
  writing a `LocationAdapter` subclass.
- `DATABASES` is now configurable via a `DATABASE_ENGINE` env var
  (defaulting to SQLite), matching the pattern well-known reusable Django
  apps (django-oscar, wagtail) use. `docker-compose.yml`'s `database`
  (MySQL) service is now behind a `mysql` Compose profile, so `make
  dev.up` runs against SQLite with no MySQL container at all unless
  explicitly opted into.

### Removed
- `RentalListing.city` (the original free-text location `CharField`), now
  that `RentalListing.location` is fully wired up. A prior migration
  best-effort backfilled `location` from `city` by name before this field
  was dropped.

### Fixed
- `make test` was silently running against real MySQL instead of SQLite -
  `settings/test.py` swaps in an in-memory SQLite `DATABASES`, but
  `docker-compose.yml`'s `web` service set `DJANGO_SETTINGS_MODULE` as a
  container-wide env var, which pytest-django only uses as a fallback
  (`os.environ.setdefault`) and therefore never actually overrode.
- `django-filter` requirement widened from `<25.2,>=23.2` to `>=26.1,<26.2`.

## [0.2.0]

### Added
- Availability search endpoint, filterable by `?listing=`, `?date_from=`,
  `?date_to=` in any combination.
- Guest booking lookup hardening, plus authenticated booking
  retrieve/update/cancel.
- Quality tooling (pylint/isort/pre-commit) brought to parity with
  `django-trips`/`django-hotels`.

### Fixed
- CI's `Unit Tests` workflow now actually runs `pytest` - its last step was
  a copy-paste of the `Quality` workflow's lint command, so no test in the
  suite ever ran on pull requests.
- `setup.py`/`setup.cfg` no longer duplicate (and drift from) each other's
  package metadata; `setup.cfg` is now the single source of truth.
- Published `install_requires` now actually matches the code's imports:
  adds `djangorestframework`, `django-filter`, and `drf-spectacular` (all
  imported by the app but missing from `0.1.0`'s metadata beyond what
  `setup.py`'s `requirements.txt`-derived list already carried), drops
  `mysqlclient`/`setuptools`/`Pillow` (none of the three is imported by
  this package - `RentalImage.image` is a plain `URLField`, not an
  `ImageField`).
- `packages = find:` no longer sweeps the dev-only `django-rentals` project
  shell and local `settings` package into the built wheel/sdist alongside
  the real `django_rentals` app.
- `LICENSE` no longer attributes the project to "The Python Packaging
  Authority" (leftover cookiecutter boilerplate).

### Changed
- Local dev/test settings (`settings/test.py`) now default to an in-memory
  SQLite database instead of requiring a running MySQL server - nothing in
  this package's models/migrations is MySQL-specific. `settings/common.py`
  (Docker/local-server dev) is unaffected and still targets MySQL.
- CI now runs the suite across a Python 3.11/3.12/3.13 x Django 4.2/5.2
  matrix instead of a single pinned combination.

## [0.1.0]
Initial release: rental operator/listing/availability/booking models, a
public read-only catalog API, guest booking create/lookup, and a
swappable `Location` model.
