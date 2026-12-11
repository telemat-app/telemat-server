#!/bin/bash
# Builds the patched matrix-rust-sdk AAR (all Android ABIs) into /mnt/data/seva/rustsdk-build/out.
set -euo pipefail
W=/mnt/data/seva/rustsdk-build; SDK=/mnt/data/seva/elementx-build/sdk
start=$(date +%s)
docker build -q -t rustsdk-builder $W/docker
if [ ! -d $SDK/ndk/29.0.14206865 ]; then
  curl -sSfo $W/ndk.zip https://dl.google.com/android/repository/android-ndk-r29-linux.zip
  mkdir -p $SDK/ndk && unzip -q $W/ndk.zip -d $SDK/ndk && mv $SDK/ndk/android-ndk-r29 $SDK/ndk/29.0.14206865 && rm $W/ndk.zip
fi
mkdir -p $W/out $W/cargo-target $W/cargo-registry
docker run --rm -u "$(id -u):$(id -g)" \
  -v $W:/w -v $SDK:/sdk -v /mnt/data/seva/elementx-build/gradle-home:/gradle-home \
  -v $W/cargo-registry:/opt/cargo/registry -e CARGO_TARGET_DIR=/w/cargo-target -e HOME=/w \
  -e GRADLE_OPTS="-Dorg.gradle.jvmargs=-Xmx6g" --entrypoint bash rustsdk-builder \
  -c 'cd /w/rck && ./scripts/build.sh -r -p /w/matrix-rust-sdk -m sdk -o /w/out/sdk-android-patched.aar'
echo "== SDK built in $(( ($(date +%s) - start) / 60 )) min"
