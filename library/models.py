"""Domain models for the library API.

The desktop app in the repository root keeps books and magazines in one
``List<LibraryItem>``. The API keeps them in one ``Item`` table with a ``kind``
column, and gives each kind its own loan period and late fee, so one call
(``item.days_late()`` / ``item.late_fee()``) returns a different answer for a
book and for a magazine, the same way ``calculateLateFee`` does in Java.
"""

from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


def validate_year(value):
    """The Java setters reject impossible years; the API does the same."""
    latest = timezone.localdate().year + 1
    if value < 1000 or value > latest:
        raise ValidationError(f"Year must be between 1000 and {latest}.")


class Item(models.Model):
    BOOK = "book"
    MAGAZINE = "magazine"
    KIND_CHOICES = [(BOOK, "Book"), (MAGAZINE, "Magazine")]

    # One place for the two loan rules (same numbers as Book.java / Magazine.java).
    LOAN_PERIOD_DAYS = {BOOK: 14, MAGAZINE: 7}
    LATE_FEE_PER_DAY = {BOOK: Decimal("2.00"), MAGAZINE: Decimal("1.00")}

    kind = models.CharField(max_length=10, choices=KIND_CHOICES)
    title = models.CharField(max_length=200)
    year = models.PositiveIntegerField(validators=[validate_year])

    # Book only.
    author = models.CharField(max_length=120, blank=True, default="")
    isbn = models.CharField(max_length=20, blank=True, default="")
    pages = models.PositiveIntegerField(null=True, blank=True)

    # Magazine only.
    publisher = models.CharField(max_length=120, blank=True, default="")
    issue_number = models.PositiveIntegerField(null=True, blank=True)

    # Loan state: every item can be borrowed, so it lives here, not per kind.
    borrowed_by = models.CharField(max_length=120, blank=True, default="")
    borrowed_on = models.DateField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(pages__isnull=True) | models.Q(pages__gte=1),
                name="item_pages_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(issue_number__isnull=True) | models.Q(issue_number__gte=1),
                name="item_issue_number_positive",
            ),
        ]

    def __str__(self):
        return f"[{self.get_kind_display()} #{self.pk}] {self.title}"

    # ------------------------------------------------------------------
    # One shared rule, a different answer per kind.
    # ------------------------------------------------------------------
    @property
    def loan_period_days(self):
        return self.LOAN_PERIOD_DAYS[self.kind]

    @property
    def late_fee_per_day(self):
        return self.LATE_FEE_PER_DAY[self.kind]

    @property
    def is_borrowed(self):
        return self.borrowed_on is not None

    @property
    def due_date(self):
        if not self.is_borrowed:
            return None
        return self.borrowed_on + timedelta(days=self.loan_period_days)

    @property
    def status(self):
        if not self.is_borrowed:
            return "available"
        return "overdue" if self.days_late() > 0 else "borrowed"

    def days_late(self, on=None):
        """Days past the loan period if the item came back on ``on`` (today by default)."""
        if not self.is_borrowed:
            return 0
        on = on or timezone.localdate()
        return max((on - self.borrowed_on).days - self.loan_period_days, 0)

    def late_fee(self, on=None):
        """Money owed if the item came back on ``on``. Decimal, never float."""
        return Decimal(self.days_late(on)) * self.late_fee_per_day

    # ------------------------------------------------------------------
    # The only two ways loan state changes.
    # ------------------------------------------------------------------
    def borrow(self, member_name, on=None):
        if self.is_borrowed:
            raise ValidationError(
                f'"{self.title}" is already borrowed by {self.borrowed_by}.'
            )
        member_name = (member_name or "").strip()
        if not member_name:
            raise ValidationError("Member name cannot be empty.")
        on = on or timezone.localdate()

        self.borrowed_by = member_name
        self.borrowed_on = on
        self.save(update_fields=["borrowed_by", "borrowed_on", "updated_at"])
        return Loan.objects.create(
            item=self,
            member_name=member_name,
            borrowed_on=on,
            due_on=self.due_date,
        )

    def give_back(self, on=None):
        if not self.is_borrowed:
            raise ValidationError(f'"{self.title}" is not borrowed.')
        on = on or timezone.localdate()
        if on < self.borrowed_on:
            raise ValidationError("Return date cannot be before the borrow date.")

        days_kept = (on - self.borrowed_on).days
        days_late = self.days_late(on)
        fee = self.late_fee(on)
        member_name = self.borrowed_by

        loan = self.loans.filter(returned_on__isnull=True).order_by("-id").first()
        if loan is not None:
            loan.returned_on = on
            loan.days_kept = days_kept
            loan.days_late = days_late
            loan.fee = fee
            loan.save(update_fields=["returned_on", "days_kept", "days_late", "fee"])

        self.borrowed_by = ""
        self.borrowed_on = None
        self.save(update_fields=["borrowed_by", "borrowed_on", "updated_at"])

        return {
            "item": self,
            "member_name": member_name,
            "days_kept": days_kept,
            "days_late": days_late,
            "fee": fee,
        }


class Loan(models.Model):
    """One borrow, kept as history even after the item comes back."""

    item = models.ForeignKey(Item, related_name="loans", on_delete=models.CASCADE)
    member_name = models.CharField(max_length=120)
    borrowed_on = models.DateField()
    due_on = models.DateField()
    returned_on = models.DateField(null=True, blank=True)
    days_kept = models.PositiveIntegerField(null=True, blank=True)
    days_late = models.PositiveIntegerField(null=True, blank=True)
    fee = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0.00"))
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-borrowed_on", "-id"]

    def __str__(self):
        state = "returned" if self.returned_on else "open"
        return f"{self.member_name} - {self.item.title} ({state})"

    @property
    def is_open(self):
        return self.returned_on is None
