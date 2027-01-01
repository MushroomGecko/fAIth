from django.urls import path

from frontend.views import main_site

urlpatterns = [
    path("<str:book>-<str:chapter>-<str:version>/", main_site.get_full_view, name="full_view"),
    path("<str:book>-<str:chapter>/", main_site.get_book_chapter_view, name="book_chapter_view"),
    path("<str:book>/", main_site.get_book_view, name="book_view"),
    path("", main_site.get_default_view, name="default_view"),
]
