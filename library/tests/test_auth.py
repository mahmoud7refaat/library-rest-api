"""Token authentication: the header a client sends, and how a token is issued."""

from django.contrib.auth import get_user_model
from django.urls import reverse

from .base import ApiTestCase


class TokenAuthTests(ApiTestCase):
    def setUp(self):
        self.user = self.make_user(password="correct-horse-123")

    def test_a_token_is_issued_for_a_valid_login(self):
        response = self.client.post(
            "/api/auth/token/",
            {"username": "member", "password": "correct-horse-123"},
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertIn("token", response.data)

    def test_a_wrong_password_gets_no_token(self):
        response = self.client.post(
            "/api/auth/token/", {"username": "member", "password": "wrong"}
        )
        self.assertEqual(response.status_code, 400)

    def test_a_token_authenticates_a_write(self):
        token = self.client.post(
            "/api/auth/token/",
            {"username": "member", "password": "correct-horse-123"},
        ).data["token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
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

    def test_a_bad_token_is_refused(self):
        self.client.credentials(HTTP_AUTHORIZATION="Token not-a-real-token")
        response = self.client.post(
            "/api/items/", {"kind": "book", "title": "X", "author": "Y", "year": 2020, "isbn": "1", "pages": 1}
        )
        self.assertEqual(response.status_code, 401)
