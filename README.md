# GSplatTools

Native Gaussian Splat compositing tools for Foundry Nuke.

GSplatTools imports compressed SOG Gaussian splats into Nuke's native `ParticleField3DGaussianSplat` workflow, where they can be rendered with `SplatRender` and combined with standard Nuke compositing tools.

Developed by **Omkar Kore**.

## Release

Current version: **0.6.3**

- Tested hosts: Nuke 17.0v1 and Nuke 17.1v1
- Tested platform: Windows x86_64
- License: MIT
- Download: [latest GitHub release](https://github.com/Omkar-kore/GsplatTools/releases/latest)
- Documentation: [Nuke Artist Guide](docs/NUKE_SOGIMPORT_USER_GUIDE.md)

Linux and macOS source/build groundwork is included, but those binaries have not yet been host-tested and are not part of this release.

## Included tools

### SOGImport

- Native SOG decoding
- Position, scale, orientation, opacity, and SH0-SH3 data
- Native Nuke Gaussian primitive output
- **Percentage-based LOD:** interactively display 1-100% of the splats for faster viewport work
- Independent viewport LOD and SH-quality controls
- Automatic 100% quality for Write renders
- Viewer Final Quality override
- Automatic SH capability detection:
  - SH0-only assets render at SH0
  - SH0-SH1 assets render at SH1
  - SH0-SH2 assets render at SH2
  - Full assets render at SH3
- Persistent source metadata and diagnostics
- Optional manual camera culling
- Nuke-managed decoded-data cache for repeated Viewer and Write evaluations

### GSplatAOV

A two-input compositing Group that preserves beauty/depth and reconstructs world position and a depth-derived surface normal. Connect the SplatRender image/depth output and the matching render camera.

### GSplatMask

A non-destructive native volume-mask setup for isolating splat regions using Nuke 3D controls.

## Installation

1. Download `GSplatTools_0.6.3_CompositorTools.zip` from Releases.
2. Extract it as `C:\Users\YOUR_NAME\.nuke\GSplatTools`.
3. Add this line to your personal `.nuke/init.py`:

```python
nuke.pluginAddPath("./GSplatTools")
```

4. Restart Nuke.
5. Open `Nodes > GSplatTools > SOG Import`.

Do not replace your personal `.nuke/init.py` with the package's internal `init.py`.

## Quick start

1. Create `GSplatTools > SOG Import`.
2. Select a `.sog` file.
3. Start at 10-20% Viewport Quality.
4. Connect `SOGImport` to Nuke's native `SplatRender` scene input.
5. Connect the matching Camera to `SplatRender`.
6. Increase viewport quality as needed. Write renders automatically use 100% splats and the highest SH degree available in the asset.

## Why SOG?

Compared with a large Gaussian PLY, SOG provides much smaller storage and practical percentage-based viewport proxies. In two matched SH3 tests totaling 7,976,079 splats, SOG used **94.10% less disk space** overall (16.96x fewer bytes).

GSplatTools v0.6.2 also retains one decoded snapshot per SOGImport node for repeated evaluations. On the tested Windows/Nuke 17.0v1 workstation, cached two-frame full-quality SOG pipelines were **17.7-18.3% faster than v0.6.1** and about **10% faster than the matched PLY pipelines**.

Caching trades RAM for speed. Nuke reports this memory under the SOGImport node and can evict it under memory pressure or through **Cache > Clear Buffers**. SOG is compressed storage, not a lower-quality render mode; visual quality depends on the exporter, quantization, and available SH degree.

## Tested results

See the **[full validation and performance test report](docs/TEST_REPORT.md)** for methodology, detailed timings, stability checks, caveats and complete test-asset attribution.

- 2,550,850-splat SH3 asset at full quality
- 9,515,693-splat SH0-only asset
- Automatic SH3 request fallback to SH0
- Nuke Viewer and Write/SplatRender evaluation
- Managed cache reuse, quality/SH invalidation, memory eviction, and 10-frame stress rendering
- Byte-identical cached and uncached EXRs for two matched SH3 assets


## Example output

<table>
  <tr>
    <td align="center"><strong>Beauty (RGB)</strong><br><img src="docs/images/nelson-ghost-town-rgb.png" alt="GSplatTools RGB beauty render" width="100%"></td>
    <td align="center"><strong>Depth</strong><br><img src="docs/images/nelson-ghost-town-depth.png" alt="GSplatTools depth pass" width="100%"></td>
  </tr>
  <tr>
    <td align="center"><strong>World Position</strong><br><img src="docs/images/nelson-ghost-town-position.png" alt="GSplatTools camera-depth-reconstructed world-position pass" width="100%"></td>
    <td align="center"><strong>Derived Normal</strong><br><img src="docs/images/nelson-ghost-town-normal.png" alt="GSplatTools depth-derived normal pass" width="100%"></td>
  </tr>
</table>

## Example Nuke workflow

### SOG import setup

![GSplatTools SOG Import dialog showing asset contents, SH availability, viewport LOD, visible splat count, and memory estimate](docs/images/gsplattools-sogimport-dialog.png)

The import dialog inspects the SOG before creating the node. It reports the available data, splat count, bounds, SH level, percentage-based viewport LOD, visible-splat estimate, and expected memory use.

### Nuke node workflow

![GSplatTools example Nuke workflow showing SOG imports, native masking, scene merging, SplatRender, AOV generation, and Write output](docs/images/gsplattools-nuke-workflow.png)

This example combines multiple SOG assets in Nuke, applies a native volume mask, merges the Gaussian scenes, renders them through `SplatRender`, and sends the result through `GSplatAOV` to a standard Write node.

### Position and Normal AOV note

`GSplatAOV` does not expose the original XYZ position or orientation of every Gaussian point. Position is reconstructed from the visible `SplatRender` depth using the matching render camera. Normal is then derived from neighbouring reconstructed-position pixels.

These are camera-view-dependent, visible-surface compositing AOVs. They change with the render camera and can contain gaps or unstable edges where projected splats are sparse, transparent, occluded, or separated by depth discontinuities. The Normal pass is not a true per-Gaussian normal.

### Example asset credit

The example images above are Nuke renders made with GSplatTools from **[Nelson Ghost Town, Car Shop - Las Vegas NV (XGRIDS PortalCam)](https://superspl.at/scene/dd8d9c8b)** by **[Paolo Tosolini](https://superspl.at/user/tosolini)**. The source Gaussian Splat is licensed under **[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)**. Changes: rendered in Foundry Nuke with GSplatTools and presented as RGB, Depth, reconstructed Position, and derived Normal outputs.

## Current boundaries

- Static SOG only
- No 4DGS playback
- No native Gaussian GeoLight relighting or self-shadow renderer
- AOV normals are reconstructed from rendered depth
- Windows is the only platform with a supplied, host-tested binary

## Build from source

See [Platform Build and Release](docs/PLATFORM_BUILD_AND_RELEASE.md).

Requirements: Nuke 17.0v1 or 17.1v1, CMake 3.20+, a matching supported compiler, and internet access during initial dependency configuration.

```bat
cd path\to\GSplatTools\native
cmake -S . -B build -G "Visual Studio 17 2022" -A x64 -DNUKE_ROOT="C:/Program Files/Nuke17.0v1"
cmake --build build --config Release --target SOGImport
```

## Source validation

```bat
python tests\validate_sog.py "path\to\asset.sog"
```

The native plugin must be tested inside the matching Nuke host.

## License

MIT License. Copyright 2026 Omkar Kore.
