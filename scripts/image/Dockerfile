# What scripts/image/build.sh needs to take a Raspberry Pi OS image apart and
# put it back together. arm64, so what runs inside the image runs natively --
# on an arm64 machine at full speed, and under emulation anywhere else.
FROM --platform=linux/arm64 debian:trixie-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
        xz-utils fdisk e2fsprogs dosfstools zerofree rsync util-linux ca-certificates \
 && rm -rf /var/lib/apt/lists/*
