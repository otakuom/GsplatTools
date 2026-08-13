from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CACHE_HEADER = (ROOT / "native" / "src" / "SOGDecodeCache.h").read_text(
    encoding="utf-8"
)
CACHE_SOURCE = (ROOT / "native" / "src" / "SOGDecodeCache.cpp").read_text(
    encoding="utf-8"
)
IMPORT_SOURCE = (ROOT / "native" / "src" / "SOGImport.cpp").read_text(
    encoding="utf-8"
)
CMAKE_SOURCE = (ROOT / "native" / "CMakeLists.txt").read_text(encoding="utf-8")
POLICY_SOURCE = (ROOT / "gsplat_quality_callbacks.py").read_text(encoding="utf-8")


def test_cache_uses_nuke_memory_manager_and_foundry_lock():
    assert "public DD::Image::MemoryHolder" in CACHE_HEADER
    assert "MemHolderFactory<SOGDecodeCache>::create" in CACHE_SOURCE
    assert "memoryFree(" in CACHE_SOURCE
    assert "memoryInfo(" in CACHE_SOURCE
    assert "DD::Image::Lock" in CACHE_SOURCE
    assert "std::mutex" not in CACHE_SOURCE


def test_expensive_decode_happens_outside_bookkeeping_locks():
    first_guard = CACHE_SOURCE.index("DD::Image::Guard guard")
    decode = CACHE_SOURCE.index("decoder.decode(")
    second_guard = CACHE_SOURCE.index("DD::Image::Guard guard", first_guard + 1)
    assert first_guard < decode < second_guard


def test_cache_key_invalidates_for_file_and_decode_options():
    assert "last_write_time" in CACHE_SOURCE
    assert "file_size" in CACHE_SOURCE
    assert "previewPercentage" in CACHE_SOURCE
    assert "sphericalHarmonicsDegree" in CACHE_SOURCE
    assert "cameraCulling" in CACHE_SOURCE
    assert "cameraPosition" in CACHE_SOURCE
    assert "cameraRotation" in CACHE_SOURCE


def test_importer_owns_one_bounded_immutable_snapshot():
    assert "SOGDecodeCache::create(this)" in IMPORT_SOURCE
    assert "std::shared_ptr<const SOGData>" in IMPORT_SOURCE
    assert "decodeCache_->acquire(" in IMPORT_SOURCE
    assert "decode cache hit" in IMPORT_SOURCE
    assert "src/SOGDecodeCache.cpp" in CMAKE_SOURCE


def test_final_frame_policy_does_not_invalidate_unchanged_geometry():
    assert "if bool(full.value()) != target_full:" in POLICY_SOURCE
    assert "if int(sh.value()) != target_sh:" in POLICY_SOURCE
    assert "if changed:\n        _invalidate(node)" in POLICY_SOURCE
