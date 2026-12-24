# A ready Rattle toolchain: the compiler, its sources and the proved standard library.
# Building this image proves the library, which takes a while. Using it does not.
FROM ubuntu:24.04@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09

ARG RATTLE_COMMIT=3237c1496bb7566637d2bacf51c67d8c984d4e56
ARG RELEASE=https://github.com/NicolasBecasAzagra/port-to-rattle-anything/releases/download/toolchain-3237c14

# nodejs and rustc run the originals of the examples.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       ca-certificates curl gcc git libc6-dev nodejs python3 rustc \
    && rm -rf /var/lib/apt/lists/*

RUN curl -fsSL -o /usr/local/bin/bazel \
       https://github.com/bazelbuild/bazelisk/releases/download/v1.31.0/bazelisk-linux-amd64 \
    && echo "37c6c243a5a0d2cb6a16a74012c108c47ae9eb5c0455251881e66e7f393a4ce1  /usr/local/bin/bazel" \
       | sha256sum -c - \
    && chmod 755 /usr/local/bin/bazel

RUN useradd --create-home rattle
USER rattle
WORKDIR /home/rattle

RUN git clone -q https://github.com/anthropics/rattle.git \
    && git -C rattle checkout -q "$RATTLE_COMMIT"

RUN mkdir -p rattle/rattle/build \
    && curl -fsSL "$RELEASE/rattle.gz" | gunzip > rattle/rattle/build/rattle \
    && echo "f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0  rattle/rattle/build/rattle" \
       | sha256sum -c - \
    && chmod 755 rattle/rattle/build/rattle

# Proves the standard library and runs the official example, so that the image is known to work.
RUN cd rattle/rattle \
    && bazel build //tests/programs/cat \
    && test "$(echo ready | bazel-bin/tests/programs/cat/cat)" = ready \
    && bazel shutdown

ENV RATTLE_REPO=/home/rattle/rattle
WORKDIR /work
