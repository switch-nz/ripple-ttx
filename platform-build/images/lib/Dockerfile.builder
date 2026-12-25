ARG BUILDER_IMAGE
FROM ${BUILDER_IMAGE}
RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      xorriso curl ca-certificates openssl xz-utils \
      parted fdisk e2fsprogs dosfstools mtools \
 && rm -rf /var/lib/apt/lists/*
