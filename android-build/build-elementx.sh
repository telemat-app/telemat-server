#!/usr/bin/env bash
# Build Seva's Element X (gplay nightly variant) on seva-pc and publish it as a
# GitHub release on telemat-app/telemat-android, where Obtainium picks it up.
#
#   ~/elementx-build/build-elementx.sh            build the seva branch and publish
#   ~/elementx-build/build-elementx.sh --no-publish   build only (APK stays in out/)
set -euo pipefail

BASE=/mnt/data/seva/elementx-build
SRC=$BASE/element-x-android
REPO=telemat-app/telemat-android
BRANCH=seva
SIGN=$HOME/matrix-work/elementx-signing
HERE=$(cd "$(dirname "$0")" && pwd)
PUBLISH=1
[ "${1:-}" = "--no-publish" ] && PUBLISH=0

mkdir -p "$BASE"/{sdk,gradle-home,out}
if [ ! -d "$SRC/.git" ]; then
  git clone --branch "$BRANCH" "https://github.com/$REPO.git" "$SRC"
fi
git -C "$SRC" fetch -q origin "$BRANCH"
git -C "$SRC" checkout -q -B "$BRANCH" "origin/$BRANCH"
git -C "$SRC" lfs pull 2>/dev/null || true
SHA=$(git -C "$SRC" rev-parse --short HEAD)

# The Rust SDK with seva's patches (own joins don't count as a room's latest event), built by
# /mnt/data/seva/rustsdk-build/build-sdk.sh. Without it the app uses the SDK from Maven.
PATCHED_SDK=/mnt/data/seva/rustsdk-build/out/sdk-android-patched.aar
rm -f "$SRC/libraries/rustsdk/matrix-rust-sdk.aar"
[ -f "$PATCHED_SDK" ] && cp "$PATCHED_SDK" "$SRC/libraries/rustsdk/matrix-rust-sdk.aar"

docker build -q -t elementx-builder "$HERE" >/dev/null

# Accept SDK licences once so Gradle can download platforms and build tools itself.
if [ ! -d "$BASE/sdk/licenses" ]; then
  docker run --rm -u "$(id -u):$(id -g)" -v "$BASE/sdk:/sdk" elementx-builder \
    sh -c 'yes | sdkmanager --sdk_root=/sdk --licenses >/dev/null'
fi

KEY_ALIAS=$(sed -n 's/^alias=//p' "$SIGN/passwords.txt")
KEY_PASS=$(sed -n 's/^key_password=//p' "$SIGN/passwords.txt")
STORE_PASS=$(sed -n 's/^store_password=//p' "$SIGN/passwords.txt")

echo "== Building $SHA"
start=$(date +%s)
docker run --rm -u "$(id -u):$(id -g)" \
  -v "$SRC:/src" -v "$BASE/sdk:/sdk" -v "$BASE/gradle-home:/gradle-home" \
  -v "$SIGN/elementx-seva.keystore:/keystore/seva.keystore:ro" \
  -e ELEMENT_ANDROID_NIGHTLY_KEYID="$KEY_ALIAS" \
  -e ELEMENT_ANDROID_NIGHTLY_KEYPASSWORD="$KEY_PASS" \
  -e ELEMENT_ANDROID_NIGHTLY_STOREPASSWORD="$STORE_PASS" \
  -e ELEMENT_ANDROID_NIGHTLY_STOREFILE=/keystore/seva.keystore \
  -e GRADLE_OPTS="-Dorg.gradle.jvmargs=-Xmx12g -XX:MaxMetaspaceSize=1g -Dkotlin.daemon.jvm.options=-Xmx6g" \
  -w /src elementx-builder ./gradlew assembleGplayNightly --stacktrace
echo "== Built in $(( ($(date +%s) - start) / 60 )) min"

APK_DIR=$SRC/app/build/outputs/apk/gplay/nightly
TAG="seva-$(date -u +%Y%m%d-%H%M)-$SHA"
cp "$APK_DIR/app-gplay-universal-nightly.apk" "$BASE/out/element-x-seva-universal.apk"
files=("$BASE/out/element-x-seva-universal.apk")
if [ -f "$APK_DIR/app-gplay-arm64-v8a-nightly.apk" ]; then
  cp "$APK_DIR/app-gplay-arm64-v8a-nightly.apk" "$BASE/out/element-x-seva-arm64.apk"
  files+=("$BASE/out/element-x-seva-arm64.apk")
fi
ls -l "${files[@]}"

if [ "$PUBLISH" = 1 ]; then
  # The notes list what changed since the previous release; the app shows them as "What's new".
  PREV_SHA=$(gh release list --repo "$REPO" --limit 20 --json tagName \
    --jq '[.[].tagName | select(test("-[0-9a-f]{7,}$"))][0]' | sed -E 's/.*-([0-9a-f]+)$/\1/')
  NOTES=$(git -C "$SRC" log --no-merges --format='- %s' "$PREV_SHA..HEAD" 2>/dev/null | head -25 || true)
  gh release create "$TAG" "${files[@]}" --repo "$REPO" \
    --target "$(git -C "$SRC" rev-parse HEAD)" --title "$TAG" \
    --notes "${NOTES:-Built on seva-pc from $SHA.}"
  echo "== Published $TAG"
fi
