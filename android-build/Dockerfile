FROM eclipse-temurin:21-jdk
RUN apt-get update && apt-get install -y --no-install-recommends unzip git git-lfs && rm -rf /var/lib/apt/lists/*
# Android command-line tools; the SDK itself lives in a mounted volume (ANDROID_HOME)
# so platforms and build tools downloaded by Gradle survive between builds.
ARG CMDLINE_TOOLS=11076708
RUN mkdir -p /opt/cmdline-tools && cd /tmp \
 && curl -fsSL -o tools.zip "https://dl.google.com/android/repository/commandlinetools-linux-${CMDLINE_TOOLS}_latest.zip" \
 && unzip -q tools.zip -d /opt/cmdline-tools && mv /opt/cmdline-tools/cmdline-tools /opt/cmdline-tools/latest && rm tools.zip
ENV ANDROID_HOME=/sdk ANDROID_SDK_ROOT=/sdk GRADLE_USER_HOME=/gradle-home \
    PATH=/opt/cmdline-tools/latest/bin:$PATH
