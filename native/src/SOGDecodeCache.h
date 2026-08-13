#pragma once

#include "SOGData.h"
#include "DDImage/MemoryHolder.h"

#include <memory>
#include <string>

namespace DD { namespace Image { class Op; } }

namespace GSplatTools {

class SOGDecoder;

class SOGDecodeCache : public DD::Image::MemoryHolder
{
public:
    static SOGDecodeCache* create(const DD::Image::Op* owner);
    ~SOGDecodeCache() override;

    bool acquire(
        const std::string& filename,
        const SOGDecodeOptions& options,
        const SOGDecoder& decoder,
        std::shared_ptr<const SOGData>& output,
        bool& cacheHit,
        std::string& error);

    bool memoryFree(size_t amount) override;
    void memoryInfo(
        DD::Image::Memory::MemoryInfoArray& output,
        const void* restrictTo) const override;
    int memoryWeight() const override;

protected:
    explicit SOGDecodeCache(const DD::Image::Op* owner);

private:
    struct Impl;
    std::unique_ptr<Impl> impl_;
};

} // namespace GSplatTools
