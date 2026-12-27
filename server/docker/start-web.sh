#!/bin/sh
set -eu

refuse() {
    echo 'Refusing invalid BOOKPILE web environment or rehearsal configuration.' >&2
    exit 1
}

site="${BOOKPILE_SITE_ADDRESS:-}"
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
        BOOKPILE_REHEARSAL_HASH="${BOOKPILE_REHEARSAL_HASH:-}"
        # Reject empty, truncated or multiline values before Caddyfile expansion.
        [ "${#BOOKPILE_REHEARSAL_HASH}" -eq 60 ] &&
            printf '%s\n' "$BOOKPILE_REHEARSAL_HASH" |
            LC_ALL=C grep -Eq '^\$2[aby]\$(1[0-4])\$[./A-Za-z0-9]{53}$' || refuse
        ;;
    staging)
        [ "$site" = "$staging_site" ] || refuse
        [ -z "${BOOKPILE_REHEARSAL_HASH:-}" ] || refuse
        ;;
    *) refuse ;;
esac
export BOOKPILE_EDGE_POLICY="$BOOKPILE_SERVER_ENVIRONMENT"
exec caddy run --config /etc/caddy/Caddyfile --adapter caddyfile
