from unittest import mock

from django.test import TestCase
from django.urls import reverse

from bookmarks.tests.helpers import BookmarkFactoryMixin


class BackgroundTasksAdminTestCase(TestCase, BookmarkFactoryMixin):
    def setUp(self):
        self.url = reverse("admin:background_tasks")
        huey_patcher = mock.patch("bookmarks.admin.huey")
        huey = huey_patcher.start()
        self.addCleanup(huey_patcher.stop)
        huey.storage.queue_size.return_value = 0
        huey.storage.sql.return_value = []

    def test_anonymous_user_redirects_to_admin_login(self):
        response = self.client.get(self.url)

        self.assertRedirects(response, f"{reverse('admin:login')}?next={self.url}")

    def test_non_staff_user_redirects_to_admin_login(self):
        self.client.force_login(self.setup_user())

        response = self.client.get(self.url)

        self.assertRedirects(response, f"{reverse('admin:login')}?next={self.url}")

    def test_staff_user_can_view_background_tasks(self):
        user = self.setup_user()
        user.is_staff = True
        user.save()
        self.client.force_login(user)

        response = self.client.get(self.url)

        self.assertContains(response, "Background tasks")
        self.assertTemplateUsed(response, "admin/background_tasks.html")
