from django.test import TestCase
from django.urls import reverse

from bookmarks.tests.helpers import BookmarkFactoryMixin


class BackgroundTasksAdminTestCase(TestCase, BookmarkFactoryMixin):
    def setUp(self):
        self.url = reverse("admin:background_tasks")

    def test_anonymous_user_redirects_to_admin_login(self):
        response = self.client.get(self.url)

        self.assertRedirects(response, f"{reverse('admin:login')}?next={self.url}")

    def test_non_staff_user_redirects_to_admin_login(self):
        self.client.force_login(self.setup_user())

        response = self.client.get(self.url)

        self.assertRedirects(response, f"{reverse('admin:login')}?next={self.url}")

    def test_inactive_staff_user_redirects_to_admin_login(self):
        user = self.setup_user()
        user.is_staff = True
        user.is_active = False
        user.save()
        self.client.force_login(user)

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

    def test_superuser_can_view_background_tasks(self):
        self.client.force_login(self.setup_superuser())

        response = self.client.get(self.url)

        self.assertContains(response, "Background tasks")
        self.assertTemplateUsed(response, "admin/background_tasks.html")
