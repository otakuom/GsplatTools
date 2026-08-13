# GSplatTools for Nuke

## Quick Start

```text
SOG asset → SOGImport → SplatRender → Viewer / Write
```

1. Install `GSplatTools` in `C:\\Users\\<user>\\.nuke\\GSplatTools` and add
   `nuke.pluginAddPath('./GSplatTools')` to your user `init.py`.
2. Restart Nuke 17.0v1 or later.
3. Choose **Nodes > GSplatTools > SOG Import**.
4. Select a `.sog` file. Start at **20% Viewport Quality** and **SH3**.
5. Connect the new SOGImport to native `SplatRender`, then connect the same
   Camera to SplatRender and view or Write the result.

GSplatTools creates the required white Constant material automatically.

## What this tool is

GSplatTools makes SOG Gaussian splats native compositing assets in Nuke. It
decodes SOG v2 data into Nuke's `ParticleField3DGaussianSplat`, then relies on
Nuke's native Viewer and SplatRender for final display and rendering.

```text
SOG archive → native C++ decoder → ParticleField3DGaussianSplat
                                       ├─ Viewer
                                       ├─ Field masking
                                       └─ SplatRender → beauty / depth / AOVs
```

The stable production component is **SOGImport v0.6.2**. `GSplatAOV` and
`GSplatMask` are compositor-focused alpha tools and should be validated in the
current Nuke host before they are used in a final script.

## Understanding SOG

Gaussian PLY normally stores many floating-point values per splat: position,
scale, rotation, opacity, colour, and spherical-harmonic (SH) coefficients.
SOG stores comparable data as a compressed bundle of metadata and packed
attribute images. GSplatTools reconstructs those values while loading; it does
not first expand the asset into a huge PLY on disk.

| Matched asset | Splats | PLY size | SOG size | Reduction |
| --- | ---: | ---: | ---: | ---: |
| Preikestolen | 2,976,886 | 670.0 MiB | 37.5 MiB | 94.40% |
| Railink Southern Ontario | 4,999,193 | 1,125.2 MiB | 68.3 MiB | 93.93% |

Across both assets, SOG required 16.96x fewer bytes. With the v0.6.2 decoded cache, full-quality two-frame pipelines were 17.7-18.3% faster than v0.6.1 and roughly 10% faster than the matched PLY pipelines on the tested machine. These are workflow measurements from one Windows/Nuke 17.0v1 system, not universal renderer claims.

The first evaluation still decodes the compressed archive. Repeated evaluations reuse one immutable decoded snapshot per SOGImport node. This consumes additional RAM while cached; Nuke reports it and may evict it through the general memory manager.

## Quality presets

| Task | Viewport Quality | SH | Viewer Final Quality |
| --- | ---: | ---: | --- |
| Layout / framing | 5–10% | SH0–SH1 | Off |
| Lookdev | 10–20% | SH2–SH3 | Off |
| Animation review | 20–50% | SH2 | Off |
| Integration review | 50–100% | SH3 | On when needed |
| Final Write | automatic 100% | automatic asset maximum SH | not required |

Use **Viewer Final Quality** only for a beauty check. A Write temporarily
forces 100% splats and the highest SH available in the asset, then restores the state that existed before render.

## SH guide

| Level | Practical meaning | Best use |
| --- | --- | --- |
| SH0 | Base colour only | fast layout and masks |
| SH1 | simple view dependence | fast lookdev |
| SH2 | more captured view dependence | normal interactive work |
| SH3 | full source appearance | review and final rendering |

SH is captured view-dependent appearance, not physical relighting.

## SOGImport controls

| Control | Meaning |
| --- | --- |
| Viewport Quality | Deterministic subset of source splats for interactive work. |
| Viewport SH | SH0–SH3 for Viewer evaluation. |
| Viewer Final Quality | 100% splats and the highest SH available in the asset in the Viewer. |
| Scale / Opacity | Multiplies Gaussian radii or opacity without modifying the source. |
| SOG Metadata | Stored source, count, bounds, generator, and archive size. |
| Camera Culling | Optional linked-camera culling; off by default. |

The bottom of the SOG Import tab displays the installed version and an **Open
Nuke User Guide** link.

## Position and Normal AOVs - alpha

Choose **Nodes > GSplatTools > Compositing > GSplatAOV** and connect:

```text
SplatRender -> GSplatAOV input 0
Camera      -> GSplatAOV input 1
GSplatAOV   -> Viewer / Write
```

It preserves `rgba` and `depth.Z`, then adds:

| Layer | Meaning |
| --- | --- |
| `Position` | Visible world position reconstructed from depth with native `DepthToPosition`. |
| `normal` | Visible-surface normal derived from neighbouring reconstructed Position pixels. |

Match the group's **SplatRender depth** setting to SplatRender's `1/Z` checkbox. `1/Z` is the native default.

These AOVs are camera-view-dependent. They represent only the surface visible to the matching render camera; they are not the original XYZ array or orientation of every Gaussian. Sparse or transparent splats, missing depth samples, occlusion boundaries, and depth discontinuities may produce holes or unstable edges. `normal` is encoded from 0-1 and is not a true per-Gaussian ellipsoid normal.

## Volume masking — alpha

Select a splat scene node, then choose **Nodes > GSplatTools > Masking >
GSplatMask**. It creates this non-destructive native graph:

```text
SOGImport → GeoDeletePoints (GSplatMask) → SplatRender
                     ↑
          FieldShape (GSplatMask_Volume)
                     ↑
              Axis (GSplatMask_Control)
```

The visible FieldShape stays top-level so Nuke's 3D Viewer can evaluate it.
For day-to-day work, select `GSplatMask_Control`: its native Axis is the single
move/rotate/scale control for the mask. Choose Sphere or Box in FieldShape, then
enable **Invert Points Mask** in GSplatMask to keep only the splats inside it.

The SOG is not modified.

## Splat editing

GSplatEdit is not included in this release. `SOGImport` remains a stable,
read-only loader; use `GSplatMask` for non-destructive Box or Sphere isolation.
Native per-splat lasso, brush, and editing will return only after a separately
validated Nuke 3D Viewer implementation is available.

## Camera culling

1. Select exactly one `SOGImport` and one unparented Camera.
2. Run **Nodes > GSplatTools > Link Selected Camera for Culling**.
3. Start at 1–10% quality and check wide moves, reflections, and camera edges.

The helper links camera transform, focal, aperture, near, and far. Start with
the default 10% padding and disable culling when off-camera splats matter.

## Performance tips

- The first evaluation of a file/quality/SH combination performs a synchronous decode.
- Later evaluations reuse the decoded snapshot and print `decode cache hit` in the console.
- File, quality, SH, or camera-culling changes intentionally create a new snapshot.
- Use **Cache > Clear Buffers** when you want Nuke to release decoded SOG memory immediately.
- Nuke can also evict the cache automatically under memory pressure.
- Start large scans at 10–20% and SH1–SH2.
- Leave Viewer Final Quality off while navigating.
- Disable unused high-resolution SOG nodes before a heavy render: current
  final-quality enforcement affects all SOGImport nodes in the script, not
  only the active Write dependency tree.
- Use a mask volume or culling only when splats are genuinely unnecessary.

## FAQ

### Why does RAM stay higher after the first full-quality evaluation?

GSplatTools keeps one decoded snapshot per SOGImport node so later frames do not reopen and decode the SOG archive. SH3 arrays can be large. Nuke tracks this memory under the node and can free it automatically; choose **Cache > Clear Buffers** to release it manually. The next evaluation will decode again.

### Why does SuperSplat look slightly different?

GSplatTools decodes attributes, while Nuke SplatRender performs final
projection, filtering, sorting, alpha accumulation, and colour handling.
Compare matched linear EXRs, camera, resolution, alpha, and SH before changing
scale, opacity, or gamma.

### Why is Write slower than the Viewer?

Writes use 100% splats and the highest SH available in the asset regardless of the interactive preview setting.

### Why does position look colourful?

`Position` stores reconstructed world-space XYZ values as RGB components, so its false-colour appearance is expected. It is reconstructed from visible `SplatRender` depth with the matching render camera; it is not the original position array for every Gaussian point.

Normal is derived from neighbouring Position pixels. Both passes are camera-view-dependent visible-surface AOVs, and gaps may appear in sparse, transparent, occluded, or discontinuous regions.

### Why is there no physical splat shadow catcher?

Native SplatRender documents beauty, depth, deep, and motion blur—not a
native-light shadow AOV for splats. A physically valid shadow catcher needs a
proxy or custom shadow solution, so GSplatTools does not fake one.

## Example asset attribution

Documentation images use **[Nelson Ghost Town, Car Shop - Las Vegas NV (XGRIDS PortalCam)](https://superspl.at/scene/dd8d9c8b)** by **[Paolo Tosolini](https://superspl.at/user/tosolini)**, licensed under **[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)**. Changes: rendered in Foundry Nuke with GSplatTools as RGB, Depth, reconstructed Position, and derived Normal outputs.

## Current limits

- SOGImport supports static **SOG v2** assets.
- Source assets are read-only.
- The first decode is synchronous; repeated matching evaluations use the Nuke-managed decoded cache.
- 4DGS, direct SOG editing, motion vectors, lasso/brush selection, Deep
  authoring, and physically correct splat shadows are not included in this release.
