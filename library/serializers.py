"""Serializers: what goes in, what comes out, and what is refused.

The read fields are the same for every item. The write fields are not: a book
needs an author, an ISBN and a page count, a magazine needs a publisher and an
issue number. That is why there is one serializer per kind, plus a plain list
serializer for the mixed catalogue.
"""

from rest_framework import serializers

from .models import Item, Loan


class ReadOnlyLoanStateMixin(serializers.Serializer):
    """Loan state is changed by /borrow/ and /return/, never by a plain PATCH."""

    id = serializers.IntegerField(read_only=True)
    kind = serializers.CharField(read_only=True)
    item_type = serializers.CharField(source="get_kind_display", read_only=True)
    status = serializers.CharField(read_only=True)
    is_borrowed = serializers.BooleanField(read_only=True)
    borrowed_by = serializers.CharField(read_only=True)
    borrowed_on = serializers.DateField(read_only=True)
    due_date = serializers.DateField(read_only=True)
    loan_period_days = serializers.IntegerField(read_only=True)
    late_fee_per_day = serializers.DecimalField(
        max_digits=5, decimal_places=2, read_only=True
    )
    days_late_today = serializers.SerializerMethodField()
    late_fee_today = serializers.SerializerMethodField()
    created_at = serializers.DateTimeField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)

    def get_days_late_today(self, obj):
        return obj.days_late()

    def get_late_fee_today(self, obj):
        return f"{obj.late_fee():.2f}"


class BookSerializer(ReadOnlyLoanStateMixin, serializers.ModelSerializer):
    author = serializers.CharField(max_length=120)
    isbn = serializers.CharField(max_length=20)
    pages = serializers.IntegerField(min_value=1)

    class Meta:
        model = Item
        fields = [
            "id",
            "kind",
            "item_type",
            "title",
            "author",
            "isbn",
            "pages",
            "year",
            "status",
            "is_borrowed",
            "borrowed_by",
            "borrowed_on",
            "due_date",
            "loan_period_days",
            "late_fee_per_day",
            "days_late_today",
            "late_fee_today",
            "created_at",
            "updated_at",
        ]

    def validate_title(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Title cannot be empty.")
        return value


class MagazineSerializer(ReadOnlyLoanStateMixin, serializers.ModelSerializer):
    publisher = serializers.CharField(max_length=120)
    issue_number = serializers.IntegerField(min_value=1)

    class Meta:
        model = Item
        fields = [
            "id",
            "kind",
            "item_type",
            "title",
            "publisher",
            "issue_number",
            "year",
            "status",
            "is_borrowed",
            "borrowed_by",
            "borrowed_on",
            "due_date",
            "loan_period_days",
            "late_fee_per_day",
            "days_late_today",
            "late_fee_today",
            "created_at",
            "updated_at",
        ]

    def validate_title(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Title cannot be empty.")
        return value


class ItemSerializer(ReadOnlyLoanStateMixin, serializers.ModelSerializer):
    """The mixed catalogue: every column of both kinds, all read-only."""

    class Meta:
        model = Item
        fields = [
            "id",
            "kind",
            "item_type",
            "title",
            "year",
            "author",
            "isbn",
            "pages",
            "publisher",
            "issue_number",
            "status",
            "is_borrowed",
            "borrowed_by",
            "borrowed_on",
            "due_date",
            "loan_period_days",
            "late_fee_per_day",
            "days_late_today",
            "late_fee_today",
            "created_at",
            "updated_at",
        ]


class BorrowSerializer(serializers.Serializer):
    member_name = serializers.CharField(max_length=120)
    borrowed_on = serializers.DateField(required=False)

    def validate_member_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Member name cannot be empty.")
        return value

    def validate_borrowed_on(self, value):
        from django.utils import timezone

        if value > timezone.localdate():
            raise serializers.ValidationError("Borrow date cannot be in the future.")
        return value


class ReturnSerializer(serializers.Serializer):
    returned_on = serializers.DateField(required=False)

    def validate_returned_on(self, value):
        from django.utils import timezone

        if value > timezone.localdate():
            raise serializers.ValidationError("Return date cannot be in the future.")
        return value


class LoanSerializer(serializers.ModelSerializer):
    item_title = serializers.CharField(source="item.title", read_only=True)
    item_type = serializers.CharField(source="item.get_kind_display", read_only=True)
    is_open = serializers.BooleanField(read_only=True)

    class Meta:
        model = Loan
        fields = [
            "id",
            "item",
            "item_title",
            "item_type",
            "member_name",
            "borrowed_on",
            "due_on",
            "returned_on",
            "days_kept",
            "days_late",
            "fee",
            "is_open",
            "created_at",
        ]


class ReturnResultSerializer(serializers.Serializer):
    """The answer to POST /items/{id}/return/."""

    item = serializers.IntegerField(source="item.pk", read_only=True)
    item_title = serializers.CharField(source="item.title", read_only=True)
    item_type = serializers.CharField(source="item.get_kind_display", read_only=True)
    member_name = serializers.CharField(read_only=True)
    days_kept = serializers.IntegerField(read_only=True)
    days_late = serializers.IntegerField(read_only=True)
    fee = serializers.DecimalField(max_digits=8, decimal_places=2, read_only=True)
