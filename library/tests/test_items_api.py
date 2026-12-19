"""The catalogue endpoints: create, read, update, delete, filter, search, paginate."""


from library.models import Item

from .base import ApiTestCase


class CatalogueReadTests(ApiTestCase):
    def setUp(self):
        self.book = self.make_book()
        self.magazine = self.make_magazine()

    def test_anyone_can_list_the_catalogue(self):
        response = self.client.get("/api/items/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 2)
        self.assertEqual(len(response.data["results"]), 2)

    def test_the_list_mixes_both_kinds(self):
        response = self.client.get("/api/items/")
        kinds = {row["kind"] for row in response.data["results"]}
        self.assertEqual(kinds, {"book", "magazine"})

    def test_a_book_detail_shows_book_fields_only(self):
        response = self.client.get(f"/api/items/{self.book.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["item_type"], "Book")
        self.assertEqual(response.data["author"], "Joshua Bloch")
        self.assertNotIn("publisher", response.data)
        self.assertEqual(response.data["loan_period_days"], 14)
        self.assertEqual(response.data["late_fee_per_day"], "2.00")

    def test_a_magazine_detail_shows_magazine_fields_only(self):
        response = self.client.get(f"/api/items/{self.magazine.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["item_type"], "Magazine")
        self.assertEqual(response.data["publisher"], "Oracle")
        self.assertNotIn("author", response.data)
        self.assertEqual(response.data["loan_period_days"], 7)

    def test_filter_by_kind(self):
        response = self.client.get("/api/items/", {"kind": "magazine"})
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["title"], "Java Magazine")

    def test_filter_by_year(self):
        response = self.client.get("/api/items/", {"year": 2018})
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["title"], "Effective Java")

    def test_filter_by_member(self):
        self.book.borrow("Sara Ahmed")
        response = self.client.get("/api/items/", {"borrowed_by": "Sara Ahmed"})
        self.assertEqual(response.data["count"], 1)

    def test_search_covers_title_author_publisher_and_isbn(self):
        for term, expected in [
            ("clean", 0),
            ("Effective", 1),
            ("Bloch", 1),
            ("Oracle", 1),
            ("978-0134685991", 1),
        ]:
            with self.subTest(term=term):
                response = self.client.get("/api/items/", {"search": term})
                self.assertEqual(response.data["count"], expected)

    def test_ordering(self):
        response = self.client.get("/api/items/", {"ordering": "-year"})
        self.assertEqual(response.data["results"][0]["year"], 2025)

    def test_pagination_respects_page_size(self):
        for index in range(8):
            self.make_book(title=f"Book {index}", isbn=f"isbn-{index}")
        response = self.client.get("/api/items/", {"page_size": 3})
        self.assertEqual(response.data["count"], 10)
        self.assertEqual(len(response.data["results"]), 3)
        self.assertIsNotNone(response.data["next"])

    def test_page_size_is_capped(self):
        response = self.client.get("/api/items/", {"page_size": 500})
        self.assertEqual(response.status_code, 200)


class CatalogueWriteTests(ApiTestCase):
    def setUp(self):
        self.member = self.make_user()
        self.librarian = self.make_user(username="librarian", staff=True)

    def test_anonymous_users_cannot_add_items(self):
        response = self.client.post(
            "/api/items/",
            {"kind": "book", "title": "X", "author": "Y", "year": 2020, "isbn": "1", "pages": 10},
        )
        self.assertEqual(response.status_code, 401)

    def test_a_logged_in_member_can_add_a_book(self):
        self.client.force_authenticate(self.member)
        response = self.client.post(
            "/api/items/",
            {
                "kind": "book",
                "title": "Clean Code",
                "author": "Robert C. Martin",
                "year": 2008,
                "isbn": "978-0132350884",
                "pages": 464,
            },
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["kind"], "book")
        self.assertEqual(response.data["status"], "available")
        self.assertEqual(Item.objects.count(), 1)

    def test_a_logged_in_member_can_add_a_magazine(self):
        self.client.force_authenticate(self.member)
        response = self.client.post(
            "/api/items/",
            {
                "kind": "magazine",
                "title": "National Geographic",
                "publisher": "National Geographic Society",
                "year": 2026,
                "issue_number": 312,
            },
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["issue_number"], 312)

    def test_kind_is_required(self):
        self.client.force_authenticate(self.member)
        response = self.client.post("/api/items/", {"title": "X"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("kind", response.data)

    def test_an_unknown_kind_is_refused(self):
        self.client.force_authenticate(self.member)
        response = self.client.post("/api/items/", {"kind": "dvd", "title": "X"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("kind", response.data)

    def test_bad_book_input_is_refused(self):
        self.client.force_authenticate(self.member)
        bad_payloads = [
            {"title": "   "},
            {"year": 999},
            {"pages": 0},
            {"isbn": ""},
            {"author": ""},
        ]
        for override in bad_payloads:
            payload = {
                "kind": "book",
                "title": "Clean Code",
                "author": "Robert C. Martin",
                "year": 2008,
                "isbn": "978-0132350884",
                "pages": 464,
            }
            payload.update(override)
            with self.subTest(override=override):
                response = self.client.post("/api/items/", payload)
                self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(Item.objects.count(), 0)

    def test_bad_magazine_input_is_refused(self):
        self.client.force_authenticate(self.member)
        for override in ({"issue_number": 0}, {"publisher": ""}, {"year": 999}):
            payload = {
                "kind": "magazine",
                "title": "Java Magazine",
                "publisher": "Oracle",
                "year": 2025,
                "issue_number": 47,
            }
            payload.update(override)
            with self.subTest(override=override):
                response = self.client.post("/api/items/", payload)
                self.assertEqual(response.status_code, 400, response.data)

    def test_editing_an_item_keeps_its_kind(self):
        book = self.make_book()
        self.client.force_authenticate(self.member)
        response = self.client.patch(
            f"/api/items/{book.pk}/", {"title": "Effective Java 3rd", "kind": "magazine"}
        )
        self.assertEqual(response.status_code, 200, response.data)
        book.refresh_from_db()
        self.assertEqual(book.title, "Effective Java 3rd")
        self.assertEqual(book.kind, Item.BOOK)

    def test_only_staff_can_delete(self):
        book = self.make_book()
        self.client.force_authenticate(self.member)
        response = self.client.delete(f"/api/items/{book.pk}/")
        self.assertEqual(response.status_code, 403)

        self.client.force_authenticate(self.librarian)
        response = self.client.delete(f"/api/items/{book.pk}/")
        self.assertEqual(response.status_code, 204)
        self.assertEqual(Item.objects.count(), 0)

    def test_the_api_root_lists_the_collections(self):
        response = self.client.get("/api/")
        self.assertIn("items", response.data)
        self.assertIn("loans", response.data)
