# Managed model cache

A managed checkpoint must declare all of the following in its model manifest:

- HTTPS source;
- safe local filename;
- expected byte size when known;
- SHA-256;
- checkpoint licence identifier;
- attribution and licence URL when applicable.

The default location is platform specific and can be overridden with `RASTER_UPSCALE_MODEL_DIR` or `--cache-dir`.

## Commands

```bash
raster-upscale models list
raster-upscale models fetch realplksr-nomos-webphoto-4x --accept-license CC-BY-4.0
raster-upscale models verify realplksr-nomos-webphoto-4x
raster-upscale models path realplksr-nomos-webphoto-4x
```

A manually downloaded file can use the same integrity gate:

```bash
raster-upscale models install realplksr-nomos-webphoto-4x \
  --file /path/to/4xNomosWebPhoto_RealPLKSR.safetensors \
  --accept-license CC-BY-4.0
```

Downloads and manual installs are written to a temporary file, checked for expected size and SHA-256, and moved atomically into the cache. A JSON receipt records provenance, licence, hash, size and installation time. No checkpoint is bundled in the application archive.
