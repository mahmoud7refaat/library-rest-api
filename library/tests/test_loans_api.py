"""Borrow, return, the fee that comes out of it, and the loan history."""

from datetime import timedelta

from django.utils import timezone

from library.models import Item, Loan

from .base import ApiTestCase


class BorrowTests(ApiTestCase):
    def setUp(self):
        self.member = self.make_user()
        self.book = self.make_book()
        self.magazine = self.make_magazine()

    def test_anonymous_users_cannot_borrow(self):
        response = self.client.post(
            f"/api/items/{self.book.pk}/borrow/", {"member_name": "Sara Ahmed"}
        )
        self.assertEqual(response.status_code, 401)

    def test_borrowing_marks_the_item_and_opens_a_loan(self):
        self.client.force_authenticate(self.member)
        today = timezone.localdate()
        response = self.client.post(
            f"/api/items/{self.book.pk}/borrow/", {"member_name": "Sara Ahmed"}
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["member_name"], "Sara Ahmed")
        self.assertEqual(response.data["borrowed_on"], today.isoformat())
        self.assertEqual(response.data["due_on"], (today + timedelta(days=14)).isoformat())
        self.assertTrue(response.data["is_open"])

        self.book.refresh_from_db()
        self.assertEqual(self.book.status, "borrowed")
        self.assertEqual(Loan.objects.count(), 1)

    def test_a_magazine_gets_the_shorter_loan(self):
        self.client.force_authenticate(self.member)
        response = self.client.post(
            f"/api/items/{self.magazine.pk}/borrow/", {"member_name": "Omar"}
        )
        self.assertEqual(response.status_code, 201, response.data)
        expected_due = (timezone.localdate() + timedelta(days=7)).isoformat()
        self.assertEqual(response.data["due_on"], expected_due)

    def test_an_item_already_out_cannot_be_borrowed_again(self):
        self.client.force_authenticate(self.member)
        self.book.borrow("Sara Ahmed")
        response = self.client.post(
            f"/api/items/{self.book.pk}/borrow/", {"member_name": "Omar"}
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("detail", response.data)

    def test_a_blank_member_name_is_refused(self):
        self.client.force_authenticate(self.member)
        response = self.client.post(
            f"/api/items/{self.book.pk}/borrow/", {"member_name": "   "}
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("member_name", response.data)

    def test_a_future_borrow_date_is_refused(self):
        self.client.force_authenticate(self.member)
        tomorrow = (timezone.localdate() + timedelta(days=1)).isoformat()
        response = self.client.post(
            f"/api/items/{self.book.pk}/borrow/",
            {"member_name": "Sara Ahmed", "borrowed_on": tomorrow},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("borrowed_on", response.data)

    def test_a_past_borrow_date_is_accepted(self):
        self.client.force_authenticate(self.member)
        past = (timezone.localdate() - timedelta(days=20)).isoformat()
        response = self.client.post(
            f"/api/items/{self.book.pk}/borrow/",
            {"member_name": "Sara Ahmed", "borrowed_on": past},
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["borrowed_on"], past)


class ReturnTests(ApiTestCase):
    def setUp(self):
        self.member = self.make_user()
        self.book = self.make_book()
        self.magazine = self.make_magazine()
        self.client.force_authenticate(self.member)

    def test_a_book_twenty_days_late_owes_twelve_pounds(self):
        self.book.borrow("Sara Ahmed", timezone.localdate() - timedelta(days=20))
        response = self.client.post(f"/api/items/{self.book.pk}/return/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["days_kept"], 20)
        self.assertEqual(response.data["days_late"], 6)
        self.assertEqual(response.data["fee"], "12.00")
        self.assertEqual(response.data["member_name"], "Sara Ahmed")

        self.book.refresh_from_db()
        self.assertEqual(self.book.status, "available")
        self.assertEqual(self.book.borrowed_by, "")

    def test_a_magazine_ten_days_late_owes_three_pounds(self):
        self.magazine.borrow("Omar", timezone.localdate() - timedelta(days=10))
        response = self.client.post(f"/api/items/{self.magazine.pk}/return/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["days_late"], 3)
        self.assertEqual(response.data["fee"], "3.00")

    def test_an_on_time_return_costs_nothing(self):
        self.book.borrow("Sara Ahmed", timezone.localdate() - timedelta(days=10))
        response = self.client.post(f"/api/items/{self.book.pk}/return/")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["days_late"], 0)
        self.assertEqual(response.data["fee"], "0.00")

    def test_returning_something_that_is_not_out_is_refused(self):
        response = self.client.post(f"/api/items/{self.book.pk}/return/")
        self.assertEqual(response.status_code, 400)
        self.assertIn("detail", response.data)

    def test_returning_before_the_borrow_date_is_refused(self):
        self.book.borrow("Sara Ahmed", timezone.localdate())
        response = self.client.post(
            f"/api/items/{self.book.pk}/return/",
            {"returned_on": (timezone.localdate() - timedelta(days=2)).isoformat()},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("detail", response.data)

    def test_a_returned_item_can_be_borrowed_again(self):
        self.book.borrow("Sara Ahmed", timezone.localdate() - timedelta(days=20))
        self.client.post(f"/api/items/{self.book.pk}/return/")
        response = self.client.post(
            f"/api/items/{self.book.pk}/borrow/", {"member_name": "Omar"}
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(Loan.objects.count(), 2)


class LoanHistoryTests(ApiTestCase):
    def setUp(self):
        self.member = self.make_user()
        self.book = self.make_book()
        self.client.force_authenticate(self.member)

    def test_history_shows_every_loan(self):
        self.book.borrow("Sara Ahmed", timezone.localdate() - timedelta(days=20))
        self.client.post(f"/api/items/{self.book.pk}/return/")
        self.book.refresh_from_db()
        self.book.borrow("Omar")

        response = self.client.get("/api/loans/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 2)
        fees = {row["fee"] for row in response.data["results"]}
        self.assertIn("12.00", fees)

    def test_open_loans_can_be_listed(self):
        self.book.borrow("Sara Ahmed", timezone.localdate() - timedelta(days=20))
        self.client.post(f"/api/items/{self.book.pk}/return/")
        self.book.refresh_from_db()
        self.book.borrow("Omar")

        response = self.client.get("/api/loans/open/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["member_name"], "Omar")

    def test_loans_can_be_filtered_by_member(self):
        self.book.borrow("Sara Ahmed", timezone.localdate() - timedelta(days=20))
        self.client.post(f"/api/items/{self.book.pk}/return/")
        self.book.refresh_from_db()
        self.book.borrow("Omar")

        response = self.client.get("/api/loans/", {"member_name": "Omar"})
        self.assertEqual(response.data["count"], 1)


class OverdueTests(ApiTestCase):
    def setUp(self):
        self.book = self.make_book()
        self.magazine = self.make_magazine()
        self.today = timezone.localdate()

    def test_overdue_lists_only_items_past_their_period(self):
        late_book = self.make_book(title="Late book", isbn="isbn-late")
        late_book.borrow("Sara Ahmed", self.today - timedelta(days=20))
        late_magazine = self.make_magazine(title="Late magazine")
        late_magazine.borrow("Omar", self.today - timedelta(days=8))
        self.book.borrow("Mona", self.today - timedelta(days=10))

        response = self.client.get("/api/items/overdue/")
        self.assertEqual(response.status_code, 200)
        titles = {row["title"] for row in response.data["results"]}
        self.assertEqual(titles, {"Late book", "Late magazine"})

    def test_overdue_shows_the_fee_owed_so_far(self):
        late_book = self.make_book(title="Late book", isbn="isbn-late")
        late_book.borrow("Sara Ahmed", self.today - timedelta(days=20))

        response = self.client.get("/api/items/overdue/")
        row = response.data["results"][0]
        self.assertEqual(row["days_late_today"], 6)
        self.assertEqual(row["late_fee_today"], "12.00")

    def test_nothing_overdue_returns_an_empty_list(self):
        response = self.client.get("/api/items/overdue/")
        self.assertEqual(response.data["count"], 0)
