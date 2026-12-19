from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from library.models import Item

# Rate limits are a production concern; switching them off keeps the tests deterministic.
NO_THROTTLE = override_settings(
    REST_FRAMEWORK={
        **settings.REST_FRAMEWORK,
        "DEFAULT_THROTTLE_RATES": {"anon": None, "user": None},
    }
)


@NO_THROTTLE
class ApiTestCase(APITestCase):
    def make_book(self, **overrides):
        data = {
            "kind": Item.BOOK,
            "title": "Effective Java",
            "author": "Joshua Bloch",
            "year": 2018,
            "isbn": "978-0134685991",
            "pages": 412,
        }
        data.update(overrides)
        return Item.objects.create(**data)

    def make_magazine(self, **overrides):
        data = {
            "kind": Item.MAGAZINE,
            "title": "Java Magazine",
            "publisher": "Oracle",
            "year": 2025,
            "issue_number": 47,
        }
        data.update(overrides)
        return Item.objects.create(**data)

    def make_user(self, username="member", staff=False, password="test-pass-123"):
        user_model = get_user_model()
        if staff:
            return user_model.objects.create_user(
                username=username, password=password, is_staff=True
            )
        return user_model.objects.create_user(username=username, password=password)

    def borrow_ago(self, item, days, member="Sara Ahmed"):
        return item.borrow(member, timezone.localdate() - timedelta(days=days))
