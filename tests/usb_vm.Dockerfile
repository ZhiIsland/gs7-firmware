FROM alpine:3.22
RUN apk add --no-cache qemu-system-aarch64 qemu-hw-usb-host qemu-hw-usb-redirect linux-lts busybox-static e2fsprogs cpio kmod zstd squashfs-tools
RUN apk add --no-cache gcc musl-dev linux-headers
