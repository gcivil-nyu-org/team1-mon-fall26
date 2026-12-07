"""Elastic Beanstalk runs .platform/hooks on a code deploy but
.platform/confighooks when only an environment variable changes. Both redeploy
the app from its source bundle, so the static files and the link to uploaded
photos have to be set up in both."""

import os
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

PLATFORM = Path(settings.BASE_DIR) / ".platform"


def commands(script):
    return [line for line in script.splitlines() if line and not line.startswith("#")]


class ConfigHookTests(SimpleTestCase):
    def script(self, path):
        script = PLATFORM / path
        self.assertTrue(script.is_file(), path)
        self.assertTrue(os.access(script, os.X_OK), f"{path} is not executable")
        content = script.read_bytes()
        self.assertNotIn(b"\r\n", content, f"{path} has Windows line endings")
        return content.decode()

    def test_static_files_are_collected_after_a_config_change(self):
        script = self.script("confighooks/predeploy/02_collectstatic.sh")
        self.assertIn("collectstatic --noinput --clear", script)
        self.assertIn("cd /var/app/staging", script)

    def test_media_link_is_made_after_a_config_change(self):
        code_deploy = self.script("hooks/predeploy/01_link_media.sh")
        config_change = self.script("confighooks/predeploy/01_link_media.sh")
        self.assertEqual(commands(code_deploy), commands(config_change))
