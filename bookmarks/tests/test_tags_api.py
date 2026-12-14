from django.urls import reverse
from rest_framework import status

from bookmarks.models import Tag
from bookmarks.tests.helpers import BookmarkFactoryMixin, LinkdingApiTestCase


class TagsApiTestCase(LinkdingApiTestCase, BookmarkFactoryMixin):
    def test_delete_tag(self):
        self.authenticate()
        tag = self.setup_tag()

        url = reverse("linkding:tag-detail", args=[tag.id])
        response = self.delete(url, expected_status_code=status.HTTP_204_NO_CONTENT)

        self.assertEqual(response.content, b"")
        self.assertFalse(Tag.objects.filter(id=tag.id).exists())

    def test_delete_tag_preserves_bookmarks_and_other_tags(self):
        self.authenticate()
        tag = self.setup_tag()
        other_tag = self.setup_tag()
        bookmark = self.setup_bookmark(tags=[tag, other_tag])

        url = reverse("linkding:tag-detail", args=[tag.id])
        self.delete(url, expected_status_code=status.HTTP_204_NO_CONTENT)

        bookmark.refresh_from_db()
        self.assertCountEqual(bookmark.tags.all(), [other_tag])
        self.assertFalse(Tag.objects.filter(id=tag.id).exists())

    def test_delete_tag_only_allows_own_tags(self):
        self.authenticate()
        other_tag = self.setup_tag(user=self.setup_user())

        url = reverse("linkding:tag-detail", args=[other_tag.id])
        self.delete(url, expected_status_code=status.HTTP_404_NOT_FOUND)

        self.assertTrue(Tag.objects.filter(id=other_tag.id).exists())

    def test_delete_missing_tag_returns_not_found(self):
        self.authenticate()
        tag = self.setup_tag()

        url = reverse("linkding:tag-detail", args=[tag.id + 1])
        self.delete(url, expected_status_code=status.HTTP_404_NOT_FOUND)

    def test_delete_tag_requires_authentication(self):
        tag = self.setup_tag()

        url = reverse("linkding:tag-detail", args=[tag.id])
        self.delete(url, expected_status_code=status.HTTP_401_UNAUTHORIZED)

        self.assertTrue(Tag.objects.filter(id=tag.id).exists())
