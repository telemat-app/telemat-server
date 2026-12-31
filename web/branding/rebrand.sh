#!/bin/sh
# Telemat branding over the stock Element Web build: icons (whatever their hashed names), page title, app name.
set -e
cd /app
for f in vector-icons/*.png; do
    size=$(basename "$f" | cut -d. -f1)
    [ -f "/tmp/branding/icon-$size.png" ] && cp "/tmp/branding/icon-$size.png" "$f"
done
mkdir -p telemat
# The privacy policy and terms (also for Google sign-in): telemat.app/privacy.html, telemat.app/terms.html.
cp /tmp/branding/privacy.html /tmp/branding/terms.html .
cp /tmp/branding/logo.svg /tmp/branding/logo-wordmark.svg /tmp/branding/background.svg /tmp/branding/welcome.html telemat/
sed -i \
    -e 's#<title>Element</title>#<title>Telemat</title>#' \
    -e 's#<meta name="application-name" content="Element">#<meta name="application-name" content="Telemat">#' \
    -e 's#<meta name="apple-mobile-web-app-title" content="Element">#<meta name="apple-mobile-web-app-title" content="Telemat">\n<meta name="apple-mobile-web-app-capable" content="yes">\n<meta name="mobile-web-app-capable" content="yes">#' \
    -e 's#https://app.element.io/themes/element/img/logos/opengraph.png#https://telemat.app/vector-icons/1024.png#' \
    index.html
grep -q '<title>Telemat</title>' index.html
# The installed app's icon: "maskable" for launchers that cut it into their own shape (Android), round for the others.
# Without a maskable one, Firefox puts the square on a grey circle.
cp /tmp/branding/app-*.png vector-icons/
icons=""
for size in 192 512; do
    for shape in maskable round; do
        purpose=any
        [ "$shape" = maskable ] && purpose=maskable
        icons="$icons{\"src\": \"/vector-icons/app-$shape-$size.png\", \"sizes\": \"${size}x$size\", \"type\": \"image/png\", \"purpose\": \"$purpose\"},"
    done
done
cat > manifest.json <<EOF
{
    "name": "Telemat",
    "short_name": "Telemat",
    "display": "standalone",
    "theme_color": "#000000",
    "background_color": "#ffffff",
    "start_url": "index.html",
    "icons": [${icons%,}]
}
EOF

# Call transcription: listens to the user's own microphone inside Element Call's page, before its scripts run, and hands
# utterances to Telemat when the user turned it on (call-tap.js).
cp /tmp/branding/call-tap.js telemat/
# With its hash, as Cloudflare and browsers keep the old one for hours otherwise.
tap=$(sha256sum telemat/call-tap.js | cut -c1-12)
sed -i "s#<head>#<head><script src=\"../../telemat/call-tap.js?v=$tap\"></script>#" widgets/element-call/index.html
grep -q 'telemat/call-tap.js' widgets/element-call/index.html

# telemat.app/.well-known/matrix/client: Matrix clients signing in with "telemat.app" find the homeserver at
# matrix.telemat.app (an alias of matrix.sevahul.com; accounts stay @name:sevahul.com).
sed -i 's#^    error_page#    location = /.well-known/matrix/client {\n        default_type application/json;\n        add_header Access-Control-Allow-Origin "*";\n        return 200 '"'"'{"m.homeserver": {"base_url": "https://matrix.telemat.app"}}'"'"';\n    }\n\n    error_page#' /etc/nginx/templates/default.conf.template
grep -q "matrix.telemat.app" /etc/nginx/templates/default.conf.template
# The accounts' old addresses (2.telemat.app...): every account now runs at telemat.app.
sed -i 's#^    error_page#    if ($host ~ "^[2-6]\\.telemat\\.app$") {\n        return 301 https://telemat.app$request_uri;\n    }\n\n    error_page#' /etc/nginx/templates/default.conf.template
grep -q "return 301 https://telemat.app" /etc/nginx/templates/default.conf.template
# The service worker must never come from a cache: Cloudflare keeps .js files for hours, and an old worker that
# fails stops every picture loading.
sed -i 's#^    error_page#    location = /sw.js {\n        add_header Cache-Control "no-cache";\n    }\n\n    error_page#' /etc/nginx/templates/default.conf.template
grep -q "location = /sw.js" /etc/nginx/templates/default.conf.template
