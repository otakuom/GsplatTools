#pragma once

#include "SOGData.h"

#include <string>

namespace GSplatTools {

class SOGDecoder
{
public:
    bool decode(
        const std::string& filename,
        const SOGDecodeOptions& options,
        SOGData& output,
        std::string& errorMessage) const;
};

} // namespace GSplatTools