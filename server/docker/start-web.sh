#!/bin/sh
set -eu

refuse() {
    echo 'Refusing invalid BOOKPILE web environment or obsolete rehearsal configuration.' >&2
    exit 1
}

site="${BOOKPILE_SITE_ADDRESS:-}"
[ -z "${BOOKPILE_REHEARSAL_HASH:-}" ] || refuse
staging_site=https://staging.bookpile.gal
case "${BOOKPILE_SERVER_ENVIRONMENT:-}" in
    production)
        [ "$site" != "$staging_site" ] || refuse
        case "$site" in
            https://?*) ;;
            *) refuse ;;
        esac
        case "${site#https://}" in
            *[!a-z0-9.-]*) refuse ;;
        esac
        ;;
    staging)
        [ "$site" = "$staging_site" ] || refuse
        ;;
    *) refuse ;;
esac
export BOOKPILE_EDGE_POLICY="$BOOKPILE_SERVER_ENVIRONMENT"
exec caddy run --config /etc/caddy/Caddyfile --adapter caddyfile
