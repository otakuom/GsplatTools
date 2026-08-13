# Proxy Viewport, Final Render, and Decoded Cache

## Material input

Nuke 17's native Gaussian primitive needs an image/material source on the `mat` input. The GSplatTools SOG Import command creates and connects a white Constant automatically.

## Viewport and final quality

- **Viewport Quality** controls the deterministic percentage of splats used interactively.
- **Viewport SH** controls interactive spherical-harmonic detail.
- **Viewer Final Quality** requests 100% splats and the highest SH level present in the asset.
- Write renders temporarily force the same final state, then restore the exact previous viewport state.
- SH0-only, SH1, and SH2 assets are capped at their actual maximum instead of incorrectly requesting SH3.

## Nuke-managed decoded cache

Nuke asks a `SourceGeomOp` to create its Gaussian primitive again during later frame and render evaluations. Its normal geometry stage cache does not preserve GSplatTools' intermediate decoded SOG arrays across every sequential Write frame.

GSplatTools v0.6.2 therefore keeps one immutable decoded snapshot per SOGImport node. The key includes:

- absolute SOG path;
- file size and modification time;
- effective preview percentage;
- requested SH degree;
- camera-culling state and camera values.

The first matching evaluation prints `decode passed`. Later evaluations print `decode cache hit`. File, quality, SH, or culling changes intentionally trigger one new decode and replace that node's previous snapshot.

## Memory behavior

Decoded SH3 arrays can be large. This is an intentional speed-for-memory tradeoff:

- Nuke reports the cache under the owning SOGImport node as `GSplatTools decoded SOG`.
- Nuke may evict it under memory pressure.
- **Cache > Clear Buffers** releases it manually.
- An evaluation already using a snapshot remains safe while Nuke requests eviction.
- The next evaluation after eviction performs a fresh decode.

The decoder does not hold a lock while opening the archive or decoding WebP data. Foundry's lock primitive protects only short cache lookup and snapshot-swap operations.

## Recommended workflow

1. Start large assets at 10-20% and SH1-SH2.
2. Navigate and frame with Viewer Final Quality off.
3. Enable Viewer Final Quality only for short checks.
4. Let Write renders apply 100% and the asset's highest available SH automatically.
5. Use **Cache > Clear Buffers** after heavy full-quality work if you need to reclaim RAM immediately.

You do not need separate viewport and render SOGImport nodes. Each additional node can own another decoded snapshot, so reuse one node where practical.

## Validated v0.6.2 behavior

- 2.98M-splat SH3: first decode followed by cache hit.
- 5M-splat SH3: first decode followed by cache hit.
- 9.52M-splat SH0: final render correctly capped at SH0 and reused the cache.
- Quality/SH changes invalidated stale snapshots.
- Nuke `memory2.clearUsage()` evicted the cache; the next frame decoded again.
- Ten-frame 5M SH3 stress render completed without a crash.
- Cached and pre-cache EXRs were byte-identical for both matched SH3 assets.
