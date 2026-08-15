# GSplatTools v0.6.2 Test Report

This report records release-validation results measured on the GSplatTools development workstation. Results describe this tested configuration and are not universal performance guarantees.

## Test environment

| Component | Configuration |
|---|---|
| Host | Foundry Nuke 17.0v1 |
| Platform | Windows x86_64 |
| Plug-in | GSplatTools v0.6.2 |
| Renderer | Nuke native SplatRender |
| Geometry | `ParticleField3DGaussianSplat` |
| Maximum tested quality | 100% splats |
| Maximum tested SH | SH3 |

## Assets tested

| Asset | Splat count | SH data | Test purpose |
|---|---:|---:|---|
| Vegetables HQ - LichtFeld Studio | 2,550,850 | SH3 | Decoder and attribute validation |
| Preikestolen, Norway | 2,976,886 | SH3 | Cache, eviction and render validation |
| Railink Southern Ontario | 4,999,193 | SH3 | Large-scene performance and stress testing |
| Nelson Ghost Town, Car Shop | 9,515,693 | SH0 | SH fallback and high-splat-count validation |

The matched SH3 storage and pipeline benchmarks used Preikestolen and Railink, totaling 7,976,079 splats.

## Storage efficiency

Compared with the corresponding Gaussian PLY data across the two matched SH3 assets:

| Measurement | Result |
|---|---:|
| Overall disk-space reduction | **94.10%** |
| Relative storage requirement | **16.96x fewer bytes** |

SOG is compressed storage, not a reduced-quality render mode. Visual fidelity still depends on the source export, quantization and available SH data.

## Cached pipeline performance

Two-frame, full-quality measurements:

| Asset | GSplatTools v0.6.1 | v0.6.2 cached | Improvement |
|---|---:|---:|---:|
| Preikestolen | 4.214 s | 3.467 s | **17.7% faster** |
| Railink | 7.099 s | 5.802 s | **18.3% faster** |

## SOG versus matched PLY pipeline

| Asset | Matched PLY | Cached SOG | SOG improvement |
|---|---:|---:|---:|
| Preikestolen | 3.887 s | 3.467 s | **10.8% faster** |
| Railink | 6.455 s | 5.802 s | **10.1% faster** |

These are complete workflow measurements on one workstation. Results can vary with hardware, memory pressure, asset structure, Nuke configuration and output resolution.

## Representative decode performance

| Asset | Splats | SH | Decode time |
|---|---:|---:|---:|
| Preikestolen | 2,976,886 | SH3 | approximately 0.70 s |
| Railink | 4,999,193 | SH3 | approximately 1.21 s |
| Nelson Ghost Town | 9,515,693 | SH0 | approximately 1.29 s |

After the first decode, matching evaluations reused the Nuke-managed decoded snapshot.

## Cache stress test

| Mode | Ten-frame time |
|---|---:|
| Cached execution | 5.25 s |
| Caches forcibly cleared | 16.34 s |

The forced-clear measurement also removes Nuke image/render cache data, so this comparison must not be interpreted as a pure SOG-decode speedup.

## Memory behaviour

| Asset | Nuke-reported decoded cache |
|---|---:|
| Preikestolen, 2.98M SH3 | approximately 693 MiB |
| Railink, 5M SH3 | approximately 1.16 GiB |

Nuke reports the cache under the owning SOGImport node and can evict it under memory pressure or through **Cache > Clear Buffers**. The next evaluation safely decodes again.

## Stability and compatibility validation

| Test | Result |
|---|---|
| 100% quality with SH3 | Passed |
| Previous full-quality SH3 crash path | Passed |
| Ten-frame 5M-splat SH3 render | Passed |
| 9.52M-splat SH0 render | Passed |
| SH0-only metadata fallback | Passed |
| Cache hit and repeated evaluation | Passed |
| Nuke-managed cache eviction and rebuild | Passed |
| 20% SH1 -> 100% SH3 -> 20% SH1 | Passed |
| SOGImport, GSplatAOV and GSplatMask creation | Passed |
| Clean Nuke process shutdown | Passed |
| Cached versus uncached EXR comparison | Byte-identical for two matched SH3 assets |
| Automated source tests | 24/24 passed at release validation |

No crash was observed in these cases. This does not guarantee stability for every SOG asset, Nuke build, GPU, driver or workstation configuration.

## SH fallback validation

| Available asset data | Final render SH |
|---|---:|
| SH0 only | SH0 |
| SH0-SH1 | SH1 |
| SH0-SH2 | SH2 |
| SH0-SH3 | SH3 |

## Test-asset attribution

The Gaussian Splat assets used for development and validation were downloaded from SuperSplat under **[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)**. GSplatTools does not redistribute the source assets.

- **[Vegetables HQ - LichtFeld Studio](https://superspl.at/scene/f592397a)** by **[Simon Bethke](https://superspl.at/user/simonbethke)** - CC BY 4.0. Changes for testing: converted/loaded in the tested formats and used for decoder and Nuke render validation.
- **[Preikestolen, Norway](https://superspl.at/scene/4e0a937d)** by **[Mykhailo Moroz (@misha_m)](https://superspl.at/user/misha_m)** - CC BY 4.0. Changes for testing: converted/loaded in matched SOG and PLY workflows and used for cache, performance and render validation.
- **[Railink Southern Ontario](https://superspl.at/scene/bd36e6f5)** by **[@jeastaman](https://superspl.at/user/jeastaman)** - CC BY 4.0. Changes for testing: converted/loaded in matched SOG and PLY workflows and used for large-scene performance and stress validation.
- **[Nelson Ghost Town, Car Shop - Las Vegas NV (XGRIDS PortalCam)](https://superspl.at/scene/dd8d9c8b)** by **[Paolo Tosolini](https://superspl.at/user/tosolini)** - CC BY 4.0. Changes for testing: rendered in Foundry Nuke with GSplatTools and used for SH0 fallback, RGB, Depth, reconstructed Position and derived Normal validation.
