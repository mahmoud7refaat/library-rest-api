"""The loan rules themselves, with no HTTP involved."""

from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from library.models import Item


class LoanRuleTests(TestCase):
    def setUp(self):
        self.today = timezone.localdate()
        self.book = Item.objects.create(
            kind=Item.BOOK,
            title="Effective Java",
            author="Joshua Bloch",
            year=2018,
            isbn="978-0134685991",
            pages=412,
        )
        self.magazine = Item.objects.create(
            kind=Item.MAGAZINE,
            title="Java Magazine",
            publisher="Oracle",
            year=2025,
            issue_number=47,
        )

    def test_loan_periods_match_the_desktop_app(self):
        self.assertEqual(self.book.loan_period_days, 14)
        self.assertEqual(self.magazine.loan_period_days, 7)

    def test_late_fee_rates_match_the_desktop_app(self):
        self.assertEqual(self.book.late_fee_per_day, Decimal("2.00"))
        self.assertEqual(self.magazine.late_fee_per_day, Decimal("1.00"))

    def test_book_is_not_late_inside_its_period(self):
        self.book.borrow("Sara Ahmed", self.today - timedelta(days=14))
        self.assertEqual(self.book.days_late(self.today), 0)
        self.assertEqual(self.book.late_fee(self.today), Decimal("0.00"))

    def test_book_is_one_day_late_after_its_period(self):
        self.book.borrow("Sara Ahmed", self.today - timedelta(days=15))
        self.assertEqual(self.book.days_late(self.today), 1)
        self.assertEqual(self.book.late_fee(self.today), Decimal("2.00"))

    def test_twenty_days_held_is_six_days_late_for_a_book(self):
        self.book.borrow("Sara Ahmed", self.today - timedelta(days=20))
        self.assertEqual(self.book.days_late(self.today), 6)
        self.assertEqual(self.book.late_fee(self.today), Decimal("12.00"))

    def test_ten_days_held_is_three_days_late_for_a_magazine(self):
        self.magazine.borrow("Omar", self.today - timedelta(days=10))
        self.assertEqual(self.magazine.days_late(self.today), 3)
        self.assertEqual(self.magazine.late_fee(self.today), Decimal("3.00"))

    def test_due_date_follows_the_period(self):
        self.book.borrow("Sara Ahmed", self.today - timedelta(days=20))
        self.assertEqual(self.book.due_date, self.today - timedelta(days=6))
        self.assertIsNone(self.magazine.due_date)

    def test_status_moves_from_available_to_borrowed_to_overdue(self):
        self.assertEqual(self.book.status, "available")
        self.book.borrow("Sara Ahmed", self.today)
        self.assertEqual(self.book.status, "borrowed")
        self.book.borrowed_on = self.today - timedelta(days=30)
        self.book.save(update_fields=["borrowed_on"])
        self.assertEqual(self.book.status, "overdue")

    def test_an_item_cannot_be_borrowed_twice(self):
        self.book.borrow("Sara Ahmed", self.today)
        with self.assertRaises(ValidationError):
            self.book.borrow("Omar", self.today)

    def test_member_name_cannot_be_empty(self):
        with self.assertRaises(ValidationError):
            self.book.borrow("   ", self.today)

    def test_an_item_that_is_not_out_cannot_be_returned(self):
        with self.assertRaises(ValidationError):
            self.book.give_back(self.today)

    def test_return_before_the_borrow_date_is_refused(self):
        self.book.borrow("Sara Ahmed", self.today)
        with self.assertRaises(ValidationError):
            self.book.give_back(self.today - timedelta(days=1))

    def test_borrowing_records_a_loan_and_returning_closes_it(self):
        loan = self.book.borrow("Sara Ahmed", self.today - timedelta(days=20))
        self.assertEqual(loan.due_on, self.today - timedelta(days=6))
        self.assertTrue(loan.is_open)

        result = self.book.give_back(self.today)
        self.assertEqual(result["days_kept"], 20)
        self.assertEqual(result["days_late"], 6)
        self.assertEqual(result["fee"], Decimal("12.00"))

        loan.refresh_from_db()
        self.assertFalse(loan.is_open)
        self.assertEqual(loan.fee, Decimal("12.00"))
        self.assertFalse(self.book.is_borrowed)
        self.assertIsNone(self.book.borrowed_on)
