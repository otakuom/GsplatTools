# Changelog

## 0.6.2 - Nuke-managed decoded cache

- Added one bounded decoded SOG snapshot per SOGImport node.
- Cache keys include absolute source path, file size/time, preview percentage, SH degree, and camera-culling settings.
- Registered decoded arrays with Nuke's `MemoryHolder` API so Nuke reports and evicts the cache through its general memory manager and **Cache > Clear Buffers**.
- Uses Foundry's lock primitive only for short lookup/swap operations; archive and WebP decoding occurs outside the lock.
- Made final-frame quality enforcement idempotent so unchanged knobs are no longer deliberately invalidated.
- Host-tested cache hits at 2.98M SH3, 5M SH3, and 9.52M SH0 splats.
- Validated quality/SH invalidation, managed eviction, ten-frame reuse, clean shutdown, and byte-identical EXR output.
- Fixed GSplatMask's Nuke 17 FieldShape token and Windows console-safe status message.
- Cached two-frame pipelines were 17.7-18.3% faster than v0.6.1 in two matched tests; retained decoded arrays increase RAM until Nuke evicts or clears them.

## 0.6.1 - stability and SH compatibility

- Removed the abandoned shared decoded-asset cache from production SOGImport.
- Fixed the native crash at exactly 100% quality with SH3 during evaluation.
- Host-tested with 2,550,850 splats and 40,813,600 SH coefficients in Nuke 17.0v1 on Windows.
- Added automatic highest-available-SH detection for SH0, SH1, SH2, and SH3 assets.
- Added native decoder fallback for unavailable higher SH requests.
- Validated an SH0-only asset with 9,515,693 splats through Nuke SplatRender.
- Updated tool credit to Developed by Omkar Kore.

## Unreleased — cross-platform build groundwork

- Added platform-aware native plugin discovery for Windows, Linux, and macOS.
- Added CMake defaults and build documentation for Nuke 17.0v1 on each host.
- Added release-layout rules for Windows `.dll`, Linux `.so`, and macOS `.dylib`.
- Windows remains the only host with a built and Nuke-tested binary in this release.

## 0.6.0 — compositor tools release

- Released SOGImport, GSplatAOV, and GSplatMask as the artist-facing toolset.
- Removed GSplatEdit and diagnostic/test menu actions from the release.

## Unreleased — selection/release boundary

- Host-validated GSplatAOV outputs separate `Position.x/y/z` and `normal.x/y/z`
  layers while preserving `rgba` and `depth.Z`.
- GSplatMask remains the supported alpha selection workflow: a native Axis
  controls a top-level FieldShape and GeoDeletePoints applies the non-destructive
  volume mask.
- `GSplatEdit` is no longer built by default. Its source remains experimental
  until it has actual Nuke 3D viewport selection rather than numeric-only knobs.
- Native SplatRender GeoLight relighting and splat shadow catching remain future
  renderer work; no misleading 2D substitute is included.

## 0.5.10 — SOGImport release

- Removed AOV and GSplatEdit commands from the artist-facing menu; both remain deferred research work.
- Hid incomplete SOG-sequence controls from the SOGImport interface.
- Final renders now restore the exact pre-render native quality and SH state captured for each SOGImport node.
- SOG decoder and `SOGImport.dll` behavior remain otherwise unchanged.
- Added an About GSplatTools node tab with version, developer, Nuke compatibility, and documentation reference.

## 0.6.0-alpha — Standalone GSplatEdit

### Added
- Separate native `GSplatEdit` node for `.sog`, Gaussian PLY, and common 32-byte `.splat` sources.
- Shared validated format layer with PLY and SPLAT read/write APIs.
- Stable source IDs, box/sphere/opacity/scale selection, keep/remove selection actions,
  selected translation, scale, opacity, and deterministic preview controls.
- Native Nuke 17 build target and standalone codec/edit test target.

### Stability boundary
- Existing `SOGImport.dll` and its decoder/runtime are unchanged.
- Brush/picker selection, `.gsedit` persistence, export buttons, and direct SOG re-encoding
  remain follow-up work after Nuke-host validation.

## 0.6.0-beta.8 — Native ShuffleCopy AOV packing

- Replaced failed internal Copy operations with two-input native `ShuffleCopy` nodes, following the manual Shuffle mapping verified in Nuke.
- Internal P RGBA now appends to `gsplat.P` over the untouched SplatRender image; normal RGBA appends to `gsplat.N` over that result.
- This corrects the issue demonstrated in the screenshot: external Shuffle was creating valid gsplat.P, while GSplatAOV itself was not.

## 0.6.0-beta.7 — Explicit AOV component packing fix

- Replaced the failed layer-level Copy mappings with explicit `rgba.red/green/blue` to `gsplat.P.red/green/blue` and `gsplat.N.red/green/blue` mappings.
- This fixes the issue where Position/Normal data appeared only in RGBA while the `gsplat.P` and `gsplat.N` layers were empty.

## 0.6.0-beta.6 — Phase B Position + Normal

- GSplatAOV now preserves original RGBA/depth and copies reconstructed world position into `gsplat.P`.
- Added BlinkScript depth-surface normal branch, copied into `gsplat.N`.
- Normal implementation is isolated from the importer/native DLL and exposes its Flip Normal option inside the internal BlinkScript node.
- Facing/Fresnel/distance/valid are deferred to the next host-validated increment because they require a live camera-position binding in the same coordinate space as the P pass.

## 0.6.0-beta.5 — Artist-facing GSplatAOV cleanup

- Removed `GSplatAOV Preflight` and `Print DepthToPosition Host Probe` from the artist-facing menu; the probe remains internal-only for maintenance.
- Replaced the menu action `Create GSplatPosition` with `Create GSplatAOV` and renamed the created Group accordingly.
- Verified Position reconstruction remains the active, working first branch; Phase B normal/facing work will be added internally without further artist diagnostic menu commands.

## 0.6.0-beta.4 — Correct DepthToPosition socket order

- Corrected the Nuke 17.0v1 internal wiring after host verification: `DepthToPosition` input 0 is the SplatRender image/depth stream and input 1 is the matching Camera.
- This fixes the reversed Camera/image wiring visible inside the previous Group.
- Phase B normal/facing work is intentionally held until this corrected P branch is verified in Nuke.

## 0.6.0-beta.3 — Deterministic external input mapping

- Explicitly assign the internal Input-node `number` knobs: external input 0 is always the SplatRender image/depth stream; external input 1 is always the matching Camera.
- The internal DepthToPosition wiring remains Camera → input 0 and SplatRender RGBA/depth → input 1, as required by Nuke.

## 0.6.0-beta.2 — Complete Nuke label API fix

- Fixed the remaining unsupported `setLabel()` calls inside the GSplatPosition Group. The two internal Inputs and native DepthToPosition node now set their labels through Nuke's supported `label` knob.
- This resolves the partial-Group creation failure that left GSplatPosition without an output connection.

## 0.6.0-beta.1 — Nuke Group API compatibility

- Fixed `GSplatPosition` creation in Nuke: Group labels now use the supported `label` knob instead of the unsupported `setLabel()` method.


- Fixed the false `DepthToPosition: MISSING` preflight result. The previous availability check used an invalid Python factory lookup; the beta uses Nuke's real node factory.
- Replaced the empty GSplatAOV placeholder with a real two-input `GSplatPosition` Group: `SplatRender + Camera -> native DepthToPosition -> P in RGB`.
- Added `AOV/Print DepthToPosition Host Probe` so the Nuke 17.0v1 knob/input contract can be captured before non-destructively packing P into `gsplat.P` and building N/Facing.
- The SOG decoder and native SOGImport DLL remain unchanged.

## 0.6.0-alpha — GSplatAOV groundwork

- Added `docs/GSPLAT_AOV_PLAN.md` with the production channel contract for P, depth-surface N, facing, distance, validity, 4D motion, SH0 proxy albedo, and relight/shadow scope.
- Added `gsplat_aov.py` runtime preflight: verifies `DepthToPosition`, documents exact SplatRender/Camera input requirements, and creates a non-destructive two-input GSplatAOV container.
- Added Nuke menu entries under `GSplatTools > AOV`.
- The validated v0.5.9 SOG decoder and `SOGImport` native source are unchanged.
- Full P/N/Facing graph authoring is blocked on Nuke 17.0v1 host validation; this package deliberately does not fabricate unverified AOV channels.

## 0.6.0-alpha — Animation Phase 1

### Added
- Timeline-driven SOG sequence playback using raw `####`, `%04d`, or `%d` patterns.
- Hold and Loop range behavior, inclusive Start/End, and Frame Offset.
- Nuke setup command that links Sequence Frame to `frame` and infers hash patterns from numbered SOG filenames.
- Explicit per-evaluation logs showing timeline frame, resolved source frame, and source file.

### Stability boundary
- Frames decode synchronously with no shared cache, worker threads, interpolation, or GPU double buffering.
- Camera culling is unchanged and should remain disabled during initial sequence tests.

## 0.5.6-alpha — Headless Render and Viewer Refresh Fix

### Fixed
- Removed the Display off/on workaround that caused duplicate geometry rebuilds and viewport lag.
- Preview changes now use a 200 ms debounced active-Viewer refresh after slider movement stops.
- Full-quality render callbacks now load from package `init.py`, including headless frame-server workers.
- Added a per-frame render safeguard while preserving and restoring viewport quality.

### Required user startup correction
- Do not put `import menu` in `C:/Users/ADMIN/.nuke/init.py`. Nuke loads `menu.py` automatically in GUI sessions; importing it from `init.py` executes GUI-only plug-ins such as PixelFudger inside headless workers and aborts frame-server startup.

## 0.5.5-alpha — Automatic Quality Evaluation

### Fixed
- Changing `Preview %` now automatically invalidates and refreshes visible native SOG geometry; artists no longer need to toggle Display manually.
- Nuke renders now temporarily force every evaluated `SOGImport` node to `Full Quality` (100%), independent of its viewport preview percentage.
- The original `Full Quality` values are restored after foreground, cancelled, and supported background renders.

### Install note
- This update changes only `menu.py`; rebuilding `SOGImport.dll` is not required.
- Replace the package, remove obsolete duplicate `bin/init.py` or `bin/menu.py` files, and restart Nuke.

## 0.5.4-alpha — Stability Rollback

### Decision
- Restored `SOGImport.cpp`, `SOGDecoder.cpp`, `SOGDecoder.h`, and `SOGData.h` byte-for-byte from the known-working v2 package.
- Removed all cache synchronization, shared scene ownership, and node auto-wiring introduced in v3/v4.

### Reason
- Both v3 and v4 crash at `MSVCP140.dll::_Thrd_yield()` through `SOGImport.dll` during `SourceEngine::processScenegraph()`.
- The common change in both failing versions is the cache/synchronization layer; v2 contains none of it.
- Native scene evaluation must be stable before quality optimization resumes.

### Workflow
- Select the SOG file first, then connect a Constant manually to `mat`.
- Use 5–20% for the interactive Viewer.
- Do not test 100% until v2 stability is reconfirmed.

## 0.5.3-alpha — Nuke Evaluation Crash Fix

### Fixed
- Removed `std::mutex`, strings, and shared cache ownership from the Nuke node instance.
- Moved synchronization to stable plugin-global storage compatible with Nuke geometry evaluation.
- Added a two-entry LRU limit for viewport and render quality caches.
- Empty SOGImport nodes now evaluate as empty sources without repeated errors.
- Removed recursive package path registration that executed GSplatTools startup twice.

### Safety
- Cache misses serialize one decode, preventing concurrent duplicate full-quality allocations.
- Scale/opacity and repeated Viewer evaluations continue to reuse immutable decoded data.

## 0.5.2-alpha — Cached Quality and Rotation Fix

### Added
- Thread-safe decoded-scene cache keyed by filename and effective quality.
- Artist-ready SOGImport menu creation with required white Constant input.
- Separate viewport-proxy and full-render branch documentation.

### Fixed
- Corrected SOG XYZW omitted-component mapping into Nuke/fdk WXYZ quaternions.
- Clamped sub-`1e-6` radii to prevent singular native transform matrices.
- Removed per-evaluation success logging that flooded the terminal.
- Full-quality evaluation no longer re-decodes the archive on every `createPrims()` call.

### Workflow
- Use a 5–20% SOGImport branch for the interactive Viewer.
- Use a separate cached 100% SOGImport branch for RenderSplats.

## 0.5.1-alpha — Native Viewport Diagnostic

### Added
- `NativeSplatProbe` diagnostic plugin target for an A/B native-viewer test.
- Nuke diagnostic menu commands for the probe and plugin search paths.
- Controlled clean-build, frame-selection, and runtime-log test procedure.

### Fixed
- Added the missing top-level CMake `project()` declaration.
- Package bootstrap now checks both common native build output locations.

### Clarified
- GeoImport's Import Scene Graph dialog is scene-file selection UI and is not required by a direct SourceGeomOp.
- Build acceptance requires explicit SOGImport and NativeSplatProbe DLL linker output.

## 0.5.0-alpha — Native Core Validation

### Added
- Clean native project structure.
- Nuke package bootstrap and native SOGImport menu command.
- Independent full-sample SOG v2 validation tool.
- Build, install, test, and milestone documentation.

### Fixed
- Native extent now responds correctly to Gaussian Scale without scaling point-cloud positions.
- Negative Scale values are prevented during native attribute authoring.

### Validated
- Complete Vegetables SOG v2 archive and all primary attribute images.
- Position, scale, quaternion, SH0, and opacity equations.
- 2,550,850 decoded records with finite primary properties.

### Known limitations
- Higher-order clustered SH is not decoded yet.
- Native Nuke visual acceptance test remains required.
- Decoded scene caching and adaptive LOD are not implemented yet.

## 0.5.5 — render-policy and node UX stabilization

- Final execution now forces 100% splats and SH3 while preserving independent viewport settings.
- Added a dedicated Viewport SH control; the native SH knob is implementation-only.
- Added persistent SOG Metadata tab with source, count, bounds, generator, SH capability, size, and render policy.
- Added Edit / Change SOG and Reload Metadata buttons directly to SOGImport.
- Removed global Edit Selected and legacy Enable Sequence Playback menu actions.
- Camera culling remains disabled until explicitly enabled by the manual camera-link action.
- Added renderer-reference validation and 4DGS package architecture documents.
- Converted tests to pytest and added render-policy regression guards.

## 0.5.6 — Apply fix and deterministic Write renders

- Fixed Edit / Change SOG Apply: it no longer writes to expression-controlled native SH.
- Metadata now refreshes automatically after Apply and script load; removed Reload Metadata.
- Reliably hides the redundant native SOG Import tab; future DLL builds omit that tab.
- Replaced unreliable `nuke.executing()` expressions with before/after render callbacks.
- Write and farm renders force 100% splats and SH3, then restore viewport settings.
- Added Viewer Final Quality for explicit 100%/SH3 Viewer validation.

## 0.5.7 — native tab targeting and log cleanup

- Restored the spaced `SOG Import` native tab containing sequence and quality controls.
- Hides only SourceGeomOp's unspaced `SOGImport` Path/Create Missing Parents tab.
- Fixed invalid Constant color construction that produced SOGMaterial parser errors.
- Guarded Apply against queued Qt signals after dialog deletion.
- Confirmed from Foundry documentation that SplatRender owns output colorspace, rasterization, RGBA/depth, motion blur, and Deep behavior.

## 0.5.8 — deployment and final-frame enforcement

- Connected Apply directly to its concrete button instead of QDialogButtonBox.accepted.
- Added per-frame render enforcement so scene rebuilds cannot restore proxy quality after beforeRender.
- Added a console version marker to identify stale installations: `Package v0.5.8 loaded`.

## 0.5.9 — Apply crash fix

- Fixed the root cause of "Apply does nothing / tab won't close": int(sh_combo.currentData())
  raised TypeError when the combo returned None, aborting before accept().
- Apply is now defensive (currentData() or 0), fully logged to the console, and always
  closes the dialog even if one step fails.
- Removed reliance on the Apply button widget inside the slot (avoids deleted-widget errors).
