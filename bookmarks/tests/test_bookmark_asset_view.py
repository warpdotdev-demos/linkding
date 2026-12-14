import base64

from django.test import TestCase
from django.urls import reverse

from bookmarks.models import BookmarkAsset
from bookmarks.tests.helpers import BookmarkFactoryMixin


class BookmarkAssetViewTestCase(TestCase, BookmarkFactoryMixin):
    def setUp(self) -> None:
        self.setup_temp_assets_dir()
        user = self.get_or_create_test_user()
        self.client.force_login(user)

    def setup_asset_with_file(self, bookmark):
        filename = f"temp_{bookmark.id}.html.gzip"
        asset = self.setup_asset(
            bookmark=bookmark, file=filename, display_name=f"Snapshot {bookmark.id}"
        )
        self.setup_asset_file(asset)
        return asset

    def setup_asset_with_uploaded_file(self, bookmark, content_type="image/png"):
        filename = f"temp_{bookmark.id}.png.gzip"
        asset = self.setup_asset(
            bookmark=bookmark,
            file=filename,
            asset_type=BookmarkAsset.TYPE_UPLOAD,
            content_type=content_type,
            display_name=f"Uploaded file {bookmark.id}.png",
        )
        self.setup_asset_file(asset)
        return asset

    def test_view_streams_asset(self):
        content = "snapshot" * 20000
        for compressed in (False, True):
            with self.subTest(gzip=compressed):
                asset = self.setup_asset(
                    bookmark=self.setup_bookmark(), gzip=compressed
                )
                self.setup_asset_file(asset, content)

                response = self.client.get(
                    reverse("linkding:assets.view", args=[asset.id])
                )

                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.streaming)
                chunks = list(response.streaming_content)
                self.assertGreater(len(chunks), 1)
                self.assertTrue(all(0 < len(chunk) <= 65536 for chunk in chunks))
                self.assertEqual(b"".join(chunks), content.encode())

    def test_reader_renders_compressed_asset(self):
        content = "<html><body><h1>Snapshot</h1></body></html>"
        asset = self.setup_asset(bookmark=self.setup_bookmark(), gzip=True)
        self.setup_asset_file(asset, content)

        response = self.client.get(reverse("linkding:assets.read", args=[asset.id]))

        self.assertFalse(response.streaming)
        self.assertContains(response, f'<template id="content">{content}</template>')

    def test_missing_asset_file(self):
        asset = self.setup_asset(bookmark=self.setup_bookmark())
        for view_name in ("linkding:assets.view", "linkding:assets.read"):
            with self.subTest(view=view_name):
                response = self.client.get(reverse(view_name, args=[asset.id]))
                self.assertEqual(response.status_code, 404)

    def view_access_test(self, view_name: str):
        # own bookmark
        bookmark = self.setup_bookmark()
        asset = self.setup_asset_with_file(bookmark)

        response = self.client.get(reverse(view_name, args=[asset.id]))
        self.assertEqual(response.status_code, 200)

        # other user's bookmark
        other_user = self.setup_user()
        bookmark = self.setup_bookmark(user=other_user)
        asset = self.setup_asset_with_file(bookmark)

        response = self.client.get(reverse(view_name, args=[asset.id]))
        self.assertEqual(response.status_code, 404)

        # shared, sharing disabled
        bookmark = self.setup_bookmark(user=other_user, shared=True)
        asset = self.setup_asset_with_file(bookmark)

        response = self.client.get(reverse(view_name, args=[asset.id]))
        self.assertEqual(response.status_code, 404)

        # unshared, sharing enabled
        profile = other_user.profile
        profile.enable_sharing = True
        profile.save()
        bookmark = self.setup_bookmark(user=other_user, shared=False)
        asset = self.setup_asset_with_file(bookmark)

        response = self.client.get(reverse(view_name, args=[asset.id]))
        self.assertEqual(response.status_code, 404)

        # shared, sharing enabled
        bookmark = self.setup_bookmark(user=other_user, shared=True)
        asset = self.setup_asset_with_file(bookmark)

        response = self.client.get(reverse(view_name, args=[asset.id]))
        self.assertEqual(response.status_code, 200)

    def view_access_guest_user_test(self, view_name: str):
        self.client.logout()

        # unshared, sharing disabled
        bookmark = self.setup_bookmark()
        asset = self.setup_asset_with_file(bookmark)

        response = self.client.get(reverse(view_name, args=[asset.id]))
        self.assertEqual(response.status_code, 404)

        # shared, sharing disabled
        bookmark = self.setup_bookmark(shared=True)
        asset = self.setup_asset_with_file(bookmark)

        response = self.client.get(reverse(view_name, args=[asset.id]))
        self.assertEqual(response.status_code, 404)

        # unshared, sharing enabled
        profile = self.get_or_create_test_user().profile
        profile.enable_sharing = True
        profile.save()
        bookmark = self.setup_bookmark(shared=False)
        asset = self.setup_asset_with_file(bookmark)

        response = self.client.get(reverse(view_name, args=[asset.id]))
        self.assertEqual(response.status_code, 404)

        # shared, sharing enabled
        bookmark = self.setup_bookmark(shared=True)
        asset = self.setup_asset_with_file(bookmark)

        response = self.client.get(reverse(view_name, args=[asset.id]))
        self.assertEqual(response.status_code, 404)

        # unshared, public sharing enabled
        profile.enable_public_sharing = True
        profile.save()
        bookmark = self.setup_bookmark(shared=False)
        asset = self.setup_asset_with_file(bookmark)

        response = self.client.get(reverse(view_name, args=[asset.id]))
        self.assertEqual(response.status_code, 404)

        # shared, public sharing enabled
        bookmark = self.setup_bookmark(shared=True)
        asset = self.setup_asset_with_file(bookmark)

        response = self.client.get(reverse(view_name, args=[asset.id]))
        self.assertEqual(response.status_code, 200)

    def test_view_access(self):
        self.view_access_test("linkding:assets.view")

    def test_view_access_guest_user(self):
        self.view_access_guest_user_test("linkding:assets.view")

    def test_reader_view_access(self):
        self.view_access_test("linkding:assets.read")

    def test_reader_view_access_guest_user(self):
        self.view_access_guest_user_test("linkding:assets.read")

    def test_snapshot_download_headers(self):
        bookmark = self.setup_bookmark()
        asset = self.setup_asset_with_file(bookmark)
        response = self.client.get(reverse("linkding:assets.view", args=[asset.id]))

        self.assertEqual(response["Content-Type"], asset.content_type)
        self.assertEqual(
            response["Content-Disposition"],
            f'inline; filename="{asset.display_name}.html"',
        )
        self.assertEqual(response["Content-Security-Policy"], "sandbox allow-scripts")

    def test_reader_view_headers(self):
        bookmark = self.setup_bookmark()
        asset = self.setup_asset_with_file(bookmark)
        response = self.client.get(reverse("linkding:assets.read", args=[asset.id]))

        self.assertEqual(response["Content-Security-Policy"], "sandbox allow-scripts")

    def test_reader_view_includes_custom_css(self):
        css = '.container > h1::before { content: "Reader\'s café & notes"; }'
        self.user.profile.custom_css = css
        self.user.profile.save()
        bookmark = self.setup_bookmark()
        asset = self.setup_asset_with_file(bookmark)

        response = self.client.get(reverse("linkding:assets.read", args=[asset.id]))

        encoded_css = base64.b64encode(css.encode("utf-8")).decode("ascii")
        self.assertContains(
            response,
            f'<link href="data:text/css;charset=utf-8;base64,{encoded_css}" rel="stylesheet" type="text/css">',
            html=True,
        )

    def test_reader_view_custom_css_cannot_inject_html(self):
        injected_script = "<script>window.cssBreakout = true</script>"
        css = f'body::before {{ content: "</style>{injected_script}"; }}'
        self.user.profile.custom_css = css
        self.user.profile.save()
        bookmark = self.setup_bookmark()
        asset = self.setup_asset_with_file(bookmark)

        response = self.client.get(reverse("linkding:assets.read", args=[asset.id]))

        self.assertNotContains(response, injected_script)
        encoded_css = base64.b64encode(css.encode("utf-8")).decode("ascii")
        self.assertContains(
            response,
            f'<link href="data:text/css;charset=utf-8;base64,{encoded_css}" rel="stylesheet" type="text/css">',
            html=True,
        )

    def test_uploaded_file_download_headers(self):
        bookmark = self.setup_bookmark()
        asset = self.setup_asset_with_uploaded_file(bookmark)
        response = self.client.get(reverse("linkding:assets.view", args=[asset.id]))

        self.assertEqual(response["Content-Type"], asset.content_type)
        self.assertEqual(
            response["Content-Disposition"],
            f'inline; filename="{asset.display_name}"',
        )
        self.assertEqual(response["Content-Security-Policy"], "sandbox allow-scripts")

    def test_uploaded_video_download_headers(self):
        bookmark = self.setup_bookmark()
        asset = self.setup_asset_with_uploaded_file(bookmark, content_type="video/mp4")
        response = self.client.get(reverse("linkding:assets.view", args=[asset.id]))

        self.assertEqual(response["Content-Type"], asset.content_type)
        self.assertEqual(
            response["Content-Disposition"],
            f'inline; filename="{asset.display_name}"',
        )
        self.assertEqual(
            response["Content-Security-Policy"], "default-src 'none'; media-src 'self';"
        )
