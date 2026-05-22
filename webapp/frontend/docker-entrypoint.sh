#!/bin/sh
set -e

if [ -z "$WEBAPP_DOMAIN" ]; then
  echo "WEBAPP_DOMAIN is not set. Add it to .env in the project root." >&2
  exit 1
fi

export WEBAPP_DOMAIN
envsubst '${WEBAPP_DOMAIN}' < /etc/nginx/templates/default.conf.template > /etc/nginx/conf.d/default.conf
exec nginx -g 'daemon off;'
