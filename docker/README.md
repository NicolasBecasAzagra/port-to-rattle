# Container image

A ready Rattle toolchain, so that you can build and prove without the many-hour bootstrap.

```sh
docker run --rm -it -v "$PWD:/work" ghcr.io/nicolasbecasazagra/port-to-rattle-anything/toolchain:3237c14
```

The image is large, about 11 GB unpacked. This repository's CI uses it to prove the examples.

Inside, `$RATTLE_REPO` is a checkout of `anthropics/rattle` with its compiler and proved standard
library. It needs an x86-64 machine with AVX2 and 16 GiB of memory. On Apple silicon it runs only
under emulation, which we have not tried.

The compiler is our own build from source, published as the
[`toolchain-3237c14` release](https://github.com/NicolasBecasAzagra/port-to-rattle-anything/releases/tag/toolchain-3237c14).
The image verifies its checksum. It is unofficial and not audited, and no theorem covers the
executable. Rattle is copyright Anthropic PBC under Apache-2.0; its license and notices are in
`$RATTLE_REPO`.
