FROM ubuntu:22.04
ENV DEBIAN_FRONTEND=noninteractive TZ=UTC LC_ALL=C
RUN apt-get -o Acquire::Retries=2 update && apt-get install -y --no-install-recommends build-essential gawk bison flex gettext texinfo patch perl python3 python-is-python3 rsync unzip file wget curl ca-certificates git bc pkg-config libncurses-dev zlib1g-dev libssl-dev libtool automake autoconf libelf-dev libxml2-utils xsltproc gperf u-boot-tools device-tree-compiler xz-utils bzip2 cpio dos2unix time vim-common fakeroot sudo && rm -rf /var/lib/apt/lists/*
RUN ln -sf /bin/bash /bin/sh && useradd -m -u 1000 builder
USER builder
WORKDIR /work/asuswrt
