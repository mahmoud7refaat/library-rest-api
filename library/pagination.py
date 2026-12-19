from rest_framework.pagination import PageNumberPagination


class StandardPagination(PageNumberPagination):
    """?page=2 and ?page_size=25, with a ceiling so one call cannot ask for everything."""

    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 50
