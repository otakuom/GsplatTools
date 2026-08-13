#include "SOGDecodeCache.h"
#include "SOGDecoder.h"

#include "DDImage/MemHolderFactory.h"
#include "DDImage/Op.h"
#include "DDImage/Thread.h"

#include <filesystem>
#include <system_error>
#include <utility>

namespace GSplatTools {
namespace {

struct CacheKey
{
    std::string path;
    std::filesystem::file_time_type modified;
    std::uintmax_t fileBytes = 0;
    SOGDecodeOptions options;
};

bool sameOptions(const SOGDecodeOptions& a, const SOGDecodeOptions& b)
{
    if (a.previewPercentage != b.previewPercentage
        || a.sphericalHarmonicsDegree != b.sphericalHarmonicsDegree
        || a.cameraCulling != b.cameraCulling) {
        return false;
    }
    for (int i = 0; i < 3; ++i) {
        if (a.cameraPosition[i] != b.cameraPosition[i]
            || a.cameraRotation[i] != b.cameraRotation[i]) {
            return false;
        }
    }
    return a.cameraFocalLength == b.cameraFocalLength
        && a.cameraHorizontalAperture == b.cameraHorizontalAperture
        && a.cameraAspect == b.cameraAspect
        && a.cameraNear == b.cameraNear
        && a.cameraFar == b.cameraFar
        && a.cameraPadding == b.cameraPadding;
}

bool sameKey(const CacheKey& a, const CacheKey& b)
{
    return a.path == b.path
        && a.modified == b.modified
        && a.fileBytes == b.fileBytes
        && sameOptions(a.options, b.options);
}

bool buildKey(
    const std::string& filename,
    const SOGDecodeOptions& options,
    CacheKey& key,
    std::string& error)
{
    std::error_code ec;
    const auto path = std::filesystem::absolute(filename, ec).lexically_normal();
    if (ec || !std::filesystem::is_regular_file(path, ec) || ec) {
        error = "SOG source is not a readable file: " + filename;
        return false;
    }
    const auto modified = std::filesystem::last_write_time(path, ec);
    if (ec) {
        error = "Could not read SOG modification time: " + filename;
        return false;
    }
    const auto bytes = std::filesystem::file_size(path, ec);
    if (ec) {
        error = "Could not read SOG file size: " + filename;
        return false;
    }
    key.path = path.string();
    key.modified = modified;
    key.fileBytes = bytes;
    key.options = options;
    return true;
}

template<class T>
size_t vectorBytes(const std::vector<T>& values)
{
    return values.capacity() * sizeof(T);
}

size_t dataBytes(const SOGData& data)
{
    return data.generator.capacity()
        + vectorBytes(data.sourceIndices)
        + vectorBytes(data.positions)
        + vectorBytes(data.scales)
        + vectorBytes(data.orientations)
        + vectorBytes(data.opacities)
        + vectorBytes(data.sphericalHarmonics);
}

} // namespace

struct SOGDecodeCache::Impl
{
    explicit Impl(const DD::Image::Op* cacheOwner) : owner(cacheOwner) {}

    const DD::Image::Op* owner = nullptr;
    mutable DD::Image::Lock lock;
    bool valid = false;
    CacheKey key;
    std::shared_ptr<const SOGData> data;
    size_t bytes = 0;
};

SOGDecodeCache* SOGDecodeCache::create(const DD::Image::Op* owner)
{
    return DD::Image::MemHolderFactory<SOGDecodeCache>::create(owner);
}

SOGDecodeCache::SOGDecodeCache(const DD::Image::Op* owner)
    : impl_(std::make_unique<Impl>(owner))
{
}

SOGDecodeCache::~SOGDecodeCache() = default;

bool SOGDecodeCache::acquire(
    const std::string& filename,
    const SOGDecodeOptions& options,
    const SOGDecoder& decoder,
    std::shared_ptr<const SOGData>& output,
    bool& cacheHit,
    std::string& error)
{
    output.reset();
    cacheHit = false;
    CacheKey requested;
    if (!buildKey(filename, options, requested, error)) {
        return false;
    }
    {
        DD::Image::Guard guard(impl_->lock);
        if (impl_->valid && impl_->data && sameKey(impl_->key, requested)) {
            output = impl_->data;
            cacheHit = true;
            return true;
        }
    }

    // Expensive archive and WebP decoding deliberately happens without a lock.
    auto decoded = std::make_shared<SOGData>();
    if (!decoder.decode(requested.path, options, *decoded, error)) {
        return false;
    }

    {
        DD::Image::Guard guard(impl_->lock);
        // Another evaluator may have completed this request first.
        if (impl_->valid && impl_->data && sameKey(impl_->key, requested)) {
            output = impl_->data;
            cacheHit = true;
            return true;
        }
        impl_->key = std::move(requested);
        impl_->bytes = dataBytes(*decoded);
        impl_->data = decoded;
        impl_->valid = true;
        output = std::move(decoded);
    }
    return true;
}

bool SOGDecodeCache::memoryFree(size_t)
{
    DD::Image::Guard guard(impl_->lock);
    if (!impl_->data || impl_->data.use_count() > 1) {
        return false;
    }
    impl_->data.reset();
    impl_->key = CacheKey{};
    impl_->bytes = 0;
    impl_->valid = false;
    return true;
}

void SOGDecodeCache::memoryInfo(
    DD::Image::Memory::MemoryInfoArray& output,
    const void*) const
{
    DD::Image::Guard guard(impl_->lock);
    if (impl_->bytes == 0) {
        return;
    }
    DD::Image::Memory::MemoryInfo info(impl_->owner, impl_->bytes);
    info.addUserData("Cache", "GSplatTools decoded SOG");
    info.addUserData("Source", impl_->key.path);
    output.push_back(info);
}

int SOGDecodeCache::memoryWeight() const
{
    DD::Image::Guard guard(impl_->lock);
    if (!impl_->data) {
        return 0;
    }
    return impl_->data.use_count() > 1 ? 1000 : 10;
}

} // namespace GSplatTools
