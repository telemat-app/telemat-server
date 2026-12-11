#!/bin/sh
# Telemat branding over the stock Element Web build: icons (whatever their hashed names), page title, app name.
set -e
cd /app
for f in vector-icons/*.png; do
    size=$(basename "$f" | cut -d. -f1)
    [ -f "/tmp/branding/icon-$size.png" ] && cp "/tmp/branding/icon-$size.png" "$f"
done
mkdir -p telemat
cp /tmp/branding/logo.svg /tmp/branding/logo-wordmark.svg /tmp/branding/background.svg /tmp/branding/welcome.html telemat/
sed -i \
    -e 's#<title>Element</title>#<title>Telemat</title>#' \
    -e 's#<meta name="application-name" content="Element">#<meta name="application-name" content="Telemat">#' \
    -e 's#https://app.element.io/themes/element/img/logos/opengraph.png#https://telemat.app/vector-icons/1024.png#' \
    index.html
sed -i -e 's#"name": "Element"#"name": "Telemat"#' -e 's#"short_name": "Element"#"short_name": "Telemat"#' -e 's#"theme_color": "\#76CFA6"#"theme_color": "\#0b8a6a"#' manifest.json
grep -q '<title>Telemat</title>' index.html
