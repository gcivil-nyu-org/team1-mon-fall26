#!/bin/bash
# Changing an environment variable in Elastic Beanstalk redeploys the app
# from its source bundle without running .ebextensions container_commands,
# so staticfiles/ was missing and every CSS and JS file gave a 404. Collect
# the static files again here, as 01_static.config does on a code deploy.
set -e

PYTHON=$(ls -d /var/app/venv/*/bin/python | head -n 1)
cd /var/app/staging
"$PYTHON" manage.py collectstatic --noinput --clear
