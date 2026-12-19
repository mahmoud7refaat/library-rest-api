"""The API itself: one viewset for items, one read-only viewset for loan history."""

from datetime import timedelta

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers as drf_serializers
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAdminUser, IsAuthenticated, IsAuthenticatedOrReadOnly
from rest_framework.response import Response

from .models import Item, Loan
from .serializers import (
    BookSerializer,
    BorrowSerializer,
    ItemSerializer,
    LoanSerializer,
    MagazineSerializer,
    ReturnResultSerializer,
    ReturnSerializer,
)

KIND_SERIALIZERS = {
    Item.BOOK: BookSerializer,
    Item.MAGAZINE: MagazineSerializer,
}


class ItemViewSet(viewsets.ModelViewSet):
    """Books and magazines in one collection.

    GET    /api/items/                 list (filter, search, order, paginate)
    POST   /api/items/                 add a book or a magazine
    GET    /api/items/{id}/            one item
    PATCH  /api/items/{id}/            edit it
    DELETE /api/items/{id}/            remove it (staff only)
    POST   /api/items/{id}/borrow/     lend it to a member
    POST   /api/items/{id}/return/     take it back and work out the fee
    GET    /api/items/overdue/         everything that is late right now
    """

    queryset = Item.objects.all()
    permission_classes = [IsAuthenticatedOrReadOnly]
    filterset_fields = ["kind", "year", "borrowed_by"]
    search_fields = ["title", "author", "publisher", "isbn"]
    ordering_fields = ["id", "title", "year", "created_at"]
    ordering = ["id"]

    # ------------------------------------------------------------------
    # Pick the right serializer for the job.
    # ------------------------------------------------------------------
    def get_serializer_class(self):
        if self.action == "create":
            kind = self.request.data.get("kind")
            serializer = KIND_SERIALIZERS.get(kind)
            if serializer is None:
                raise drf_serializers.ValidationError(
                    {"kind": f"Send kind=book or kind=magazine (got {kind!r})."}
                )
            return serializer
        if self.action in ("update", "partial_update"):
            return KIND_SERIALIZERS[self.get_object().kind]
        if self.action == "retrieve":
            return KIND_SERIALIZERS[self.get_object().kind]
        if self.action == "borrow":
            return BorrowSerializer
        if self.action == "give_back":
            return ReturnSerializer
        return ItemSerializer

    def get_permissions(self):
        if self.action in ("borrow", "give_back"):
            return [IsAuthenticated()]
        if self.action == "destroy":
            return [IsAdminUser()]
        return super().get_permissions()

    def perform_create(self, serializer):
        serializer.save(kind=self.request.data.get("kind"))

    # ------------------------------------------------------------------
    # Borrow / return
    # ------------------------------------------------------------------
    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated])
    def borrow(self, request, pk=None):
        item = self.get_object()
        payload = BorrowSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            loan = item.borrow(
                payload.validated_data["member_name"],
                payload.validated_data.get("borrowed_on"),
            )
        except DjangoValidationError as exc:
            raise drf_serializers.ValidationError({"detail": exc.messages})
        return Response(LoanSerializer(loan).data, status=status.HTTP_201_CREATED)

    @action(
        detail=True,
        methods=["post"],
        permission_classes=[IsAuthenticated],
        url_path="return",
    )
    def give_back(self, request, pk=None):
        item = self.get_object()
        payload = ReturnSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            result = item.give_back(payload.validated_data.get("returned_on"))
        except DjangoValidationError as exc:
            raise drf_serializers.ValidationError({"detail": exc.messages})
        return Response(ReturnResultSerializer(result).data)

    # ------------------------------------------------------------------
    # Everything that is late right now
    # ------------------------------------------------------------------
    @action(detail=False, methods=["get"])
    def overdue(self, request):
        today = timezone.localdate()
        book_cutoff = today - timedelta(days=Item.LOAN_PERIOD_DAYS[Item.BOOK] + 1)
        magazine_cutoff = today - timedelta(
            days=Item.LOAN_PERIOD_DAYS[Item.MAGAZINE] + 1
        )
        queryset = Item.objects.filter(
            Q(kind=Item.BOOK, borrowed_on__lte=book_cutoff)
            | Q(kind=Item.MAGAZINE, borrowed_on__lte=magazine_cutoff)
        )
        page = self.paginate_queryset(queryset)
        serializer = ItemSerializer(page if page is not None else queryset, many=True)
        if page is not None:
            return self.get_paginated_response(serializer.data)
        return Response(serializer.data)


class LoanViewSet(viewsets.ReadOnlyModelViewSet):
    """Borrowing history. Read-only: loans are created by /items/{id}/borrow/."""

    queryset = Loan.objects.select_related("item").all()
    serializer_class = LoanSerializer
    permission_classes = [IsAuthenticatedOrReadOnly]
    filterset_fields = ["item", "member_name", "returned_on"]
    search_fields = ["member_name", "item__title"]
    ordering_fields = ["borrowed_on", "due_on", "returned_on", "fee"]
    ordering = ["-borrowed_on", "-id"]

    @action(detail=False, methods=["get"])
    def open(self, request):
        queryset = self.filter_queryset(self.get_queryset().filter(returned_on__isnull=True))
        page = self.paginate_queryset(queryset)
        serializer = self.get_serializer(page if page is not None else queryset, many=True)
        if page is not None:
            return self.get_paginated_response(serializer.data)
        return Response(serializer.data)
