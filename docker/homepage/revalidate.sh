#!/bin/sh
set -eu

# Fresh images contain a prerendered demo dashboard even when /app/config is mounted.
for attempt in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
    if wget -q -T 2 -Y off -O - http://localhost:3000/api/revalidate | grep -q '"revalidated":true'; then
        exit 0
    fi
    sleep 1
done

echo "Homepage configuration revalidation failed" >&2
exit 1
