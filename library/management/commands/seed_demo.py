"""Fill an empty database with the same five sample items the desktop app starts with.

    python manage.py seed_demo
    python manage.py seed_demo --reset          # delete the items first
    python manage.py seed_demo --with-user      # also create a staff login for the API
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone
from django.utils.crypto import get_random_string

from library.models import Item, Loan

SAMPLE_BOOKS = [
    ("Effective Java", "Joshua Bloch", 2018, "978-0134685991", 412),
    ("Clean Code", "Robert C. Martin", 2008, "978-0132350884", 464),
    ("Head First Java", "Kathy Sierra", 2022, "978-1491910771", 752),
]
SAMPLE_MAGAZINES = [
    ("National Geographic", "National Geographic Society", 2026, 312),
    ("Java Magazine", "Oracle", 2025, 47),
]


class Command(BaseCommand):
    help = "Add the five sample library items (and one 20-day-old loan)."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete items and loans first.")
        parser.add_argument("--with-user", action="store_true", help="Create a staff user 'librarian'.")

    def handle(self, *args, **options):
        if options["reset"]:
            Loan.objects.all().delete()
            Item.objects.all().delete()
            self.stdout.write("Deleted every item and loan.")

        if not Item.objects.exists():
            for title, author, year, isbn, pages in SAMPLE_BOOKS:
                Item.objects.create(
                    kind=Item.BOOK, title=title, author=author, year=year, isbn=isbn, pages=pages
                )
            for title, publisher, year, issue in SAMPLE_MAGAZINES:
                Item.objects.create(
                    kind=Item.MAGAZINE,
                    title=title,
                    publisher=publisher,
                    year=year,
                    issue_number=issue,
                )
            first_book = Item.objects.filter(kind=Item.BOOK).order_by("id").first()
            first_book.borrow("Sara Ahmed", timezone.localdate() - timedelta(days=20))
            self.stdout.write(self.style.SUCCESS("Added 5 sample items; book #1 is 20 days overdue."))
        else:
            self.stdout.write("Items already exist, nothing added.")

        if options["with_user"]:
            user_model = get_user_model()
            user, created = user_model.objects.get_or_create(
                username="librarian",
                defaults={"is_staff": True, "is_superuser": True},
            )
            if created:
                password = get_random_string(16)
                user.set_password(password)
                user.save(update_fields=["password"])
                self.stdout.write(
                    self.style.WARNING(
                        f"Staff user 'librarian' created with password: {password}\n"
                        "Save it now, it is not shown again, and change it before deploying."
                    )
                )
            else:
                self.stdout.write("User 'librarian' already exists, left untouched.")
