"""The same deployment settings as test_settings.py, read in this process.

test_settings.py loads the settings in a separate Python process, which the
coverage report can't see. Here config/settings.py is run again as a plain
file with a given environment, so the live settings Django uses are left
alone and the coverage report counts the lines."""

import os
import runpy
import sys
import tempfile
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

from .test_settings import BASE_DIR, DEPLOY_VARS

SETTINGS_FILE = str(BASE_DIR / "config" / "settings.py")


def run_settings(argv=("manage.py",), **env):
    """The settings made from `env` (on top of a clean environment)."""
    clean = {k: v for k, v in os.environ.items() if k not in DEPLOY_VARS}
    clean.update(env)
    with (
        mock.patch.dict(os.environ, clean, clear=True),
        mock.patch.object(sys, "argv", list(argv)),
    ):
        return runpy.run_path(SETTINGS_FILE)


class HttpsSettingsTests(SimpleTestCase):
    def test_https_behind_cloudfront(self):
        s = run_settings(
            DJANGO_SECRET_KEY="x",
            DJANGO_HTTPS="True",
            DJANGO_PROXY_SSL_HEADER="HTTP_CLOUDFRONT_FORWARDED_PROTO",
            DJANGO_HSTS_SECONDS="60",
            DJANGO_CANONICAL_HOST="d123abc.cloudfront.net",
        )
        self.assertTrue(s["SESSION_COOKIE_SECURE"])
        self.assertTrue(s["CSRF_COOKIE_SECURE"])
        self.assertTrue(s["SECURE_SSL_REDIRECT"])
        self.assertEqual(s["SECURE_HSTS_SECONDS"], 60)
        self.assertEqual(
            s["SECURE_PROXY_SSL_HEADER"], ("HTTP_CLOUDFRONT_FORWARDED_PROTO", "https")
        )
        self.assertIn("d123abc.cloudfront.net", s["ALLOWED_HOSTS"])
        self.assertIn("https://d123abc.cloudfront.net", s["CSRF_TRUSTED_ORIGINS"])
        self.assertNotIn("https://127.0.0.1", s["CSRF_TRUSTED_ORIGINS"])

    def test_canonical_host_without_https(self):
        s = run_settings(DJANGO_SECRET_KEY="x", DJANGO_CANONICAL_HOST="pawpal.test")
        self.assertIn("pawpal.test", s["ALLOWED_HOSTS"])
        self.assertNotIn("CSRF_TRUSTED_ORIGINS", s)

    def test_canonical_host_already_allowed_isnt_added_twice(self):
        s = run_settings(DJANGO_SECRET_KEY="x", DJANGO_CANONICAL_HOST="localhost")
        self.assertEqual(s["ALLOWED_HOSTS"].count("localhost"), 1)


class SecretKeyTests(SimpleTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.key_file = Path(tmp.name) / "secret_key"

    def test_key_is_made_once_and_kept(self):
        first = run_settings(DJANGO_SECRET_KEY_FILE=str(self.key_file))["SECRET_KEY"]
        self.assertEqual(self.key_file.read_text(), first)
        self.assertEqual(self.key_file.stat().st_mode & 0o777, 0o600)
        again = run_settings(DJANGO_SECRET_KEY_FILE=str(self.key_file))
        self.assertEqual(again["SECRET_KEY"], first)

    def test_where_the_key_is_kept(self):
        s = run_settings(DJANGO_SECRET_KEY="x")
        find = s["_secret_key_file"]
        with mock.patch.object(Path, "is_dir", return_value=False):
            self.assertEqual(find(), BASE_DIR / ".secret_key")
        with mock.patch.object(Path, "is_dir", return_value=True):
            self.assertEqual(find(), Path("/var/app/data/secret_key"))
        with mock.patch.dict(os.environ, {"DJANGO_SECRET_KEY_FILE": "/k"}):
            self.assertEqual(find(), Path("/k"))


class ServerSettingsTests(SimpleTestCase):
    def test_rds_database(self):
        db = run_settings(
            DJANGO_SECRET_KEY="x",
            RDS_HOSTNAME="db.example.com",
            RDS_DB_NAME="pawpal",
            RDS_USERNAME="pawpal",
            RDS_PASSWORD="pw",
            RDS_PORT="5433",
        )["DATABASES"]["default"]
        self.assertEqual(db["ENGINE"], "django.db.backends.postgresql")
        self.assertEqual(db["HOST"], "db.example.com")
        self.assertEqual(db["PORT"], "5433")

    def test_smtp_email(self):
        mail = run_settings(
            DJANGO_SECRET_KEY="x",
            EMAIL_HOST="smtp.example.com",
            EMAIL_PORT="465",
            EMAIL_USE_TLS="False",
        )["MAILERS"]["default"]
        self.assertEqual(mail["BACKEND"], "django.core.mail.backends.smtp.EmailBackend")
        self.assertEqual(mail["OPTIONS"]["port"], 465)
        self.assertFalse(mail["OPTIONS"]["use_tls"])

    def test_trusted_proxies(self):
        self.assertEqual(run_settings(DJANGO_SECRET_KEY="x")["TRUSTED_PROXIES"], 1)
        s = run_settings(DJANGO_SECRET_KEY="x", TRUSTED_PROXIES="2")
        self.assertEqual(s["TRUSTED_PROXIES"], 2)

    def test_the_site_keeps_the_secure_password_hasher(self):
        s = run_settings(argv=("gunicorn", "config.wsgi"), DJANGO_SECRET_KEY="x")
        self.assertNotIn("PASSWORD_HASHERS", s)
        self.assertFalse(s["DEBUG"])
