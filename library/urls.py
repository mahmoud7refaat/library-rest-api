from django.urls import include, path
from rest_framework.authtoken.views import obtain_auth_token
from rest_framework.routers import DefaultRouter

from .views import ItemViewSet, LoanViewSet

router = DefaultRouter()
router.register("items", ItemViewSet, basename="item")
router.register("loans", LoanViewSet, basename="loan")

urlpatterns = [
    path("", include(router.urls)),
    path("auth/token/", obtain_auth_token, name="api-token"),
    path("auth/", include("rest_framework.urls")),
]
