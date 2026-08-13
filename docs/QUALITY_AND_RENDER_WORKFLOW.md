# Proxy Viewport and Full-Quality Render Workflow

## Material input

Nuke 17's native Gaussian primitive is not visible until the `mat` input has an image/material source. The GSplatTools menu command now creates and connects a white Constant automatically. This is currently required by Nuke's native scene behavior.

## Why 100% previously froze

Nuke calls `createPrims()` repeatedly during Viewer and render evaluation. The old plugin reopened the ZIP, decoded five WebPs, rebuilt all arrays, and allocated native buffers on every call. At 100% this caused repeated allocations of hundreds of MB.

The updated plugin caches decoded data by:

- absolute SOG filename
- effective preview percentage

Scale, Opacity, Viewer refreshes, and other display evaluations reuse the cache. A quality or file change intentionally performs one new decode.

## Recommended node setup

Use two SOGImport nodes pointing to the same file:

### Viewport branch

- Preview: 5–20%
- Full Quality: off
- Connect directly to the 3D Viewer

### Render branch

- Preview: 100%
- Full Quality: on
- Connect to RenderSplats and the render camera
- Do not connect this full-quality branch to an interactive 3D Viewer while navigating

Each node owns one cache. The first evaluation of the render branch still has to decode and upload all 2.55 million splats once; later evaluations reuse it.

## Expected console behavior

On a new file or quality:

```text
[GSplatTools] cache miss: decoding | percentage=100.000
[GSplatTools] cache stored | percentage=100.000 displayed=2550850
```

Normal repeated evaluation should print neither message. If `cache miss` repeats without changing the file or percentage, send the full log.

## Rotation/scale correction

This version also:

- maps SOG's XYZW omitted-component tags into Nuke's WXYZ quaternion constructor correctly;
- clamps radii below `1e-6` scene units to avoid singular transform matrices and `OrthogonalizeBasis` warning floods.

The clamp only affects sub-microscopic splats and should not visibly change the asset.


## Automatic quality behavior (0.5.5)

`Preview %` is now viewport-only:

- Changing it automatically refreshes visible SOG geometry by cycling the native `display` switch off and back on.
- Starting a Nuke render temporarily enables `Full Quality` on SOGImport nodes, so a 20% viewport proxy renders with 100% of the splats.
- When rendering ends or is cancelled, each node's original `Full Quality` value is restored.

The implementation is in `menu.py`; no native DLL rebuild is needed. Restart Nuke after replacing the package so the callbacks register once.
