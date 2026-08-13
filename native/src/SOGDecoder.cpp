#include "SOGDecoder.h"

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <vector>

#include <miniz.h>
#include <nlohmann/json.hpp>
#include <webp/decode.h>

namespace GSplatTools {
namespace {

using Clock = std::chrono::steady_clock;
using Json = nlohmann::json;

constexpr float kInverse255 = 1.0f / 255.0f;
constexpr float kInverse65535 = 1.0f / 65535.0f;
constexpr float kInverseSqrt2 = 0.7071067811865475244f;
constexpr double kDegreesToRadians = 0.017453292519943295769;

Vec3f rotateInverseXYZ(const Vec3f& value, const double rotation[3])
{
    double x = value.x;
    double y = value.y;
    double z = value.z;

    // Inverse of the common XYZ camera transform: undo Z, then Y, then X.
    const double rz = -rotation[2] * kDegreesToRadians;
    const double cz = std::cos(rz);
    const double sz = std::sin(rz);
    const double zx = x * cz - y * sz;
    const double zy = x * sz + y * cz;
    x = zx; y = zy;

    const double ry = -rotation[1] * kDegreesToRadians;
    const double cy = std::cos(ry);
    const double sy = std::sin(ry);
    const double yx = x * cy + z * sy;
    const double yz = -x * sy + z * cy;
    x = yx; z = yz;

    const double rx = -rotation[0] * kDegreesToRadians;
    const double cx = std::cos(rx);
    const double sx = std::sin(rx);
    const double xy = y * cx - z * sx;
    const double xz = y * sx + z * cx;
    y = xy; z = xz;

    return Vec3f{static_cast<float>(x), static_cast<float>(y), static_cast<float>(z)};
}

bool insideCameraFrustum(
    const Vec3f& position,
    const Vec3f& scale,
    const SOGDecodeOptions& options)
{
    if (!options.cameraCulling) {
        return true;
    }

    const Vec3f relative{
        position.x - static_cast<float>(options.cameraPosition[0]),
        position.y - static_cast<float>(options.cameraPosition[1]),
        position.z - static_cast<float>(options.cameraPosition[2])
    };
    const Vec3f camera = rotateInverseXYZ(relative, options.cameraRotation);
    const double depth = -static_cast<double>(camera.z);
    const double radius = std::max({
        std::abs(static_cast<double>(scale.x)),
        std::abs(static_cast<double>(scale.y)),
        std::abs(static_cast<double>(scale.z))
    });

    if (depth + radius < options.cameraNear
        || depth - radius > options.cameraFar) {
        return false;
    }

    const double focal = std::max(1.0e-6, options.cameraFocalLength);
    const double aperture = std::max(1.0e-6, options.cameraHorizontalAperture);
    const double aspect = std::max(1.0e-6, options.cameraAspect);
    const double expansion = 1.0 + std::max(0.0, options.cameraPadding);
    const double tanHalfHorizontal = (aperture / (2.0 * focal)) * expansion;
    const double tanHalfVertical = tanHalfHorizontal / aspect;

    return std::abs(static_cast<double>(camera.x))
            <= depth * tanHalfHorizontal + radius
        && std::abs(static_cast<double>(camera.y))
            <= depth * tanHalfVertical + radius;
}

double secondsBetween(
    const Clock::time_point& start,
    const Clock::time_point& end)
{
    return std::chrono::duration<double>(end - start).count();
}

std::string normalizeArchiveName(std::string name)
{
    std::replace(name.begin(), name.end(), '\\', '/');

    while (name.rfind("./", 0) == 0) {
        name.erase(0, 2);
    }

    return name;
}

bool isSafeArchiveName(const std::string& name)
{
    const std::string normalized = normalizeArchiveName(name);

    return !normalized.empty()
        && normalized.front() != '/'
        && normalized.find(':') == std::string::npos
        && normalized.find("../") == std::string::npos
        && normalized != "..";
}

class ZipArchive
{
public:
    explicit ZipArchive(const std::string& filename)
    {
        std::memset(&archive_, 0, sizeof(archive_));

        if (!mz_zip_reader_init_file(
                &archive_,
                filename.c_str(),
                0)) {
            throw std::runtime_error(
                "Could not open the SOG file as a ZIP archive.");
        }

        open_ = true;

        const mz_uint count =
            mz_zip_reader_get_num_files(&archive_);

        for (mz_uint index = 0; index < count; ++index) {
            mz_zip_archive_file_stat stat{};

            if (!mz_zip_reader_file_stat(
                    &archive_,
                    index,
                    &stat)) {
                throw std::runtime_error(
                    "Could not inspect a SOG archive entry.");
            }

            if (stat.m_is_directory) {
                continue;
            }

            const std::string name =
                normalizeArchiveName(stat.m_filename);

            if (!isSafeArchiveName(name)) {
                throw std::runtime_error(
                    "Unsafe path in SOG archive: " + name);
            }

            if (!entries_.emplace(name, index).second) {
                throw std::runtime_error(
                    "Duplicate path in SOG archive: " + name);
            }
        }
    }

    ~ZipArchive()
    {
        if (open_) {
            mz_zip_reader_end(&archive_);
        }
    }

    ZipArchive(const ZipArchive&) = delete;
    ZipArchive& operator=(const ZipArchive&) = delete;

    std::vector<std::uint8_t> read(
        const std::string& requestedName)
    {
        const std::string name =
            normalizeArchiveName(requestedName);

        const auto iterator = entries_.find(name);

        if (iterator == entries_.end()) {
            throw std::runtime_error(
                "Required SOG asset is missing: " + name);
        }

        size_t extractedSize = 0;

        void* extracted = mz_zip_reader_extract_to_heap(
            &archive_,
            iterator->second,
            &extractedSize,
            0);

        if (extracted == nullptr) {
            throw std::runtime_error(
                "Could not extract SOG asset: " + name);
        }

        std::vector<std::uint8_t> result(extractedSize);

        if (extractedSize > 0) {
            std::memcpy(
                result.data(),
                extracted,
                extractedSize);
        }

        mz_free(extracted);
        return result;
    }

private:
    mz_zip_archive archive_{};
    bool open_ = false;
    std::unordered_map<std::string, mz_uint> entries_;
};

struct ImageRGBA
{
    int width = 0;
    int height = 0;
    std::vector<std::uint8_t> pixels;

    std::size_t pixelCount() const
    {
        return static_cast<std::size_t>(width)
            * static_cast<std::size_t>(height);
    }

    const std::uint8_t* pixel(std::size_t index) const
    {
        return pixels.data() + index * 4;
    }
};

ImageRGBA decodeWebP(
    const std::vector<std::uint8_t>& encoded,
    const std::string& logicalName)
{
    if (encoded.empty()) {
        throw std::runtime_error(
            "WebP asset is empty: " + logicalName);
    }

    int width = 0;
    int height = 0;

    if (!WebPGetInfo(
            encoded.data(),
            encoded.size(),
            &width,
            &height)) {
        throw std::runtime_error(
            "Invalid WebP data: " + logicalName);
    }

    std::uint8_t* decoded = WebPDecodeRGBA(
        encoded.data(),
        encoded.size(),
        &width,
        &height);

    if (decoded == nullptr) {
        throw std::runtime_error(
            "Could not decode WebP: " + logicalName);
    }

    const std::size_t byteCount =
        static_cast<std::size_t>(width)
        * static_cast<std::size_t>(height)
        * 4;

    ImageRGBA image;
    image.width = width;
    image.height = height;
    image.pixels.assign(decoded, decoded + byteCount);

    WebPFree(decoded);
    return image;
}

void requireObject(
    const Json& parent,
    const char* name)
{
    if (!parent.contains(name)
        || !parent.at(name).is_object()) {
        throw std::runtime_error(
            std::string("Missing metadata object: ") + name);
    }
}

void requireArray(
    const Json& parent,
    const char* name,
    std::size_t minimumSize)
{
    if (!parent.contains(name)
        || !parent.at(name).is_array()
        || parent.at(name).size() < minimumSize) {
        throw std::runtime_error(
            std::string("Invalid metadata array: ") + name);
    }
}

std::string requiredFile(
    const Json& property,
    std::size_t index,
    const char* propertyName)
{
    requireArray(property, "files", index + 1);

    const Json& value = property.at("files").at(index);

    if (!value.is_string()) {
        throw std::runtime_error(
            std::string("Invalid filename for ")
            + propertyName);
    }

    const std::string filename =
        normalizeArchiveName(value.get<std::string>());

    if (!isSafeArchiveName(filename)) {
        throw std::runtime_error(
            "Unsafe metadata asset path: " + filename);
    }

    return filename;
}

std::array<float, 3> requiredFloat3(
    const Json& object,
    const char* name)
{
    requireArray(object, name, 3);

    if (object.at(name).size() != 3) {
        throw std::runtime_error(
            std::string(name)
            + " must contain exactly three values.");
    }

    std::array<float, 3> result{};

    for (std::size_t axis = 0; axis < 3; ++axis) {
        const double value =
            object.at(name).at(axis).get<double>();

        if (!std::isfinite(value)) {
            throw std::runtime_error(
                std::string(name)
                + " contains a non-finite value.");
        }

        result[axis] = static_cast<float>(value);
    }

    return result;
}

std::vector<float> requiredCodebook(
    const Json& property,
    const char* propertyName)
{
    requireArray(property, "codebook", 256);

    if (property.at("codebook").size() != 256) {
        throw std::runtime_error(
            std::string(propertyName)
            + " codebook must contain 256 entries.");
    }

    std::vector<float> result(256);

    for (std::size_t index = 0; index < 256; ++index) {
        const double value =
            property.at("codebook").at(index).get<double>();

        if (!std::isfinite(value)) {
            throw std::runtime_error(
                std::string(propertyName)
                + " codebook contains non-finite data.");
        }

        result[index] = static_cast<float>(value);
    }

    return result;
}

void validateMatchingImage(
    const ImageRGBA& reference,
    const ImageRGBA& candidate,
    const std::string& candidateName)
{
    if (reference.width != candidate.width
        || reference.height != candidate.height) {
        throw std::runtime_error(
            "Property-image dimensions do not match: "
            + candidateName);
    }
}

float symmetricUnlog(float value)
{
    return std::copysign(
        std::expm1(std::abs(value)),
        value);
}

Vec3f decodePosition(
    const std::uint8_t* lower,
    const std::uint8_t* upper,
    const std::array<float, 3>& minimums,
    const std::array<float, 3>& maximums)
{
    float decoded[3]{};

    for (std::size_t axis = 0; axis < 3; ++axis) {
        const std::uint16_t quantized =
            static_cast<std::uint16_t>(lower[axis])
            | (
                static_cast<std::uint16_t>(upper[axis])
                << 8
            );

        const float normalized =
            static_cast<float>(quantized)
            * kInverse65535;

        const float logValue =
            minimums[axis]
            + normalized
            * (maximums[axis] - minimums[axis]);

        decoded[axis] = symmetricUnlog(logValue);
    }

    return {
        decoded[0],
        decoded[1],
        decoded[2]
    };
}

Vec3f decodeScale(
    const std::uint8_t* pixel,
    const std::vector<float>& codebook)
{
    return {
        std::exp(codebook[pixel[0]]),
        std::exp(codebook[pixel[1]]),
        std::exp(codebook[pixel[2]])
    };
}

Quatf decodeQuaternion(
    const std::uint8_t* pixel)
{
    const int mode =
        static_cast<int>(pixel[3]) - 252;

    if (mode < 0 || mode > 3) {
        throw std::runtime_error(
            "Quaternion alpha must be 252, 253, 254, or 255.");
    }

    const auto decodeComponent =
        [](std::uint8_t value) {
            return (
                static_cast<float>(value)
                * kInverse255
                - 0.5f
            ) * 2.0f * kInverseSqrt2;
        };

    const float a = decodeComponent(pixel[0]);
    const float b = decodeComponent(pixel[1]);
    const float c = decodeComponent(pixel[2]);

    const float omitted = std::sqrt(std::max(
        0.0f,
        1.0f - a * a - b * b - c * c));

    Quatf result;

    switch (mode) {
        case 0:
            result = {omitted, a, b, c};
            break;

        case 1:
            result = {a, omitted, b, c};
            break;

        case 2:
            result = {a, b, omitted, c};
            break;

        case 3:
            result = {a, b, c, omitted};
            break;

        default:
            throw std::runtime_error(
                "Internal quaternion decoding error.");
    }

    const float lengthSquared =
        result.w * result.w
        + result.x * result.x
        + result.y * result.y
        + result.z * result.z;

    if (!(lengthSquared > 0.0f)
        || !std::isfinite(lengthSquared)) {
        throw std::runtime_error(
            "Decoded quaternion is invalid.");
    }

    const float inverseLength =
        1.0f / std::sqrt(lengthSquared);

    result.w *= inverseLength;
    result.x *= inverseLength;
    result.y *= inverseLength;
    result.z *= inverseLength;

    return result;
}

std::vector<std::size_t> deterministicIndices(
    std::size_t totalCount,
    double percentage)
{
    percentage = std::clamp(
        percentage,
        1.0,
        100.0);

    std::size_t keepCount =
        static_cast<std::size_t>(std::ceil(
            static_cast<double>(totalCount)
            * percentage
            / 100.0));

    keepCount = std::clamp<std::size_t>(
        keepCount,
        1,
        totalCount);

    std::vector<std::size_t> indices;
    indices.reserve(keepCount);

    for (std::size_t outputIndex = 0;
         outputIndex < keepCount;
         ++outputIndex) {
        indices.push_back(
            (outputIndex * totalCount) / keepCount);
    }

    return indices;
}

void updateExtent(
    const Vec3f& position,
    const Vec3f& scale,
    Vec3f& minimum,
    Vec3f& maximum,
    bool first)
{
    const float radius = std::max({
        scale.x,
        scale.y,
        scale.z
    });

    const Vec3f lower{
        position.x - radius,
        position.y - radius,
        position.z - radius
    };

    const Vec3f upper{
        position.x + radius,
        position.y + radius,
        position.z + radius
    };

    if (first) {
        minimum = lower;
        maximum = upper;
        return;
    }

    minimum.x = std::min(minimum.x, lower.x);
    minimum.y = std::min(minimum.y, lower.y);
    minimum.z = std::min(minimum.z, lower.z);

    maximum.x = std::max(maximum.x, upper.x);
    maximum.y = std::max(maximum.y, upper.y);
    maximum.z = std::max(maximum.z, upper.z);
}

bool finiteVec3(const Vec3f& value)
{
    return std::isfinite(value.x)
        && std::isfinite(value.y)
        && std::isfinite(value.z);
}

} // namespace

bool SOGDecoder::decode(
    const std::string& filename,
    const SOGDecodeOptions& options,
    SOGData& output,
    std::string& errorMessage) const
{
    output.clear();
    errorMessage.clear();

    const auto totalStart = Clock::now();

    try {
        if (filename.empty()) {
            throw std::runtime_error(
                "No SOG file was selected.");
        }

        const auto archiveStart = Clock::now();

        ZipArchive archive(filename);
        const auto metadataBytes =
            archive.read("meta.json");

        const Json metadata = Json::parse(
            metadataBytes.begin(),
            metadataBytes.end());

        output.archiveReadSeconds =
            secondsBetween(
                archiveStart,
                Clock::now());

        if (!metadata.contains("version")
            || !metadata.at("version").is_number_integer()) {
            throw std::runtime_error(
                "meta.json has no valid version.");
        }

        output.version =
            metadata.at("version").get<int>();

        if (output.version != 2) {
            throw std::runtime_error(
                "Unsupported SOG version: "
                + std::to_string(output.version));
        }

        if (!metadata.contains("count")
            || !metadata.at("count").is_number_integer()) {
            throw std::runtime_error(
                "meta.json has no valid count.");
        }

        const long long countValue =
            metadata.at("count").get<long long>();

        if (countValue <= 0) {
            throw std::runtime_error(
                "SOG count must be greater than zero.");
        }

        output.sourceCount =
            static_cast<std::size_t>(countValue);

        if (metadata.contains("asset")
            && metadata.at("asset").is_object()
            && metadata.at("asset").contains("generator")
            && metadata.at("asset").at("generator").is_string()) {
            output.generator =
                metadata.at("asset").at("generator")
                    .get<std::string>();
        }

        requireObject(metadata, "means");
        requireObject(metadata, "scales");
        requireObject(metadata, "quats");
        requireObject(metadata, "sh0");

        const Json& meansMeta = metadata.at("means");
        const Json& scalesMeta = metadata.at("scales");
        const Json& quatsMeta = metadata.at("quats");
        const Json& sh0Meta = metadata.at("sh0");
        int availableSHDegree = 0;
        if (metadata.contains("shN")) {
            requireObject(metadata, "shN");
            const Json& shNMeta = metadata.at("shN");
            if (!shNMeta.contains("bands") || !shNMeta.at("bands").is_number_integer() || shNMeta.at("bands").get<int>() <= 0) {
                throw std::runtime_error("SOG shN metadata has no valid bands value.");
            }
            availableSHDegree = std::clamp(shNMeta.at("bands").get<int>(), 0, 3);
        }
        const int requestedSHDegree = std::min(std::clamp(options.sphericalHarmonicsDegree, 0, 3), availableSHDegree);
        const bool decodeHigherSH = requestedSHDegree > 0;

        const auto meansMinimum =
            requiredFloat3(meansMeta, "mins");

        const auto meansMaximum =
            requiredFloat3(meansMeta, "maxs");

        for (std::size_t axis = 0; axis < 3; ++axis) {
            if (meansMaximum[axis] < meansMinimum[axis]) {
                throw std::runtime_error(
                    "Position maximum is smaller than minimum.");
            }
        }

        const auto scaleCodebook =
            requiredCodebook(scalesMeta, "scales");

        const auto sh0Codebook =
            requiredCodebook(sh0Meta, "sh0");

        const std::string meansLowerName =
            requiredFile(meansMeta, 0, "means");

        const std::string meansUpperName =
            requiredFile(meansMeta, 1, "means");

        const std::string scalesName =
            requiredFile(scalesMeta, 0, "scales");

        const std::string quaternionsName =
            requiredFile(quatsMeta, 0, "quats");

        const std::string sh0Name =
            requiredFile(sh0Meta, 0, "sh0");

        std::vector<float> shNCodebook;
        std::string shNCentroidsName;
        std::string shNLabelsName;
        if (decodeHigherSH) {
            const Json& shNMeta = metadata.at("shN");
            shNCodebook = requiredCodebook(shNMeta, "shN");
            shNCentroidsName = requiredFile(shNMeta, 0, "shN");
            shNLabelsName = requiredFile(shNMeta, 1, "shN");
        }

        const auto imageStart = Clock::now();

        const ImageRGBA meansLower = decodeWebP(
            archive.read(meansLowerName),
            meansLowerName);

        const ImageRGBA meansUpper = decodeWebP(
            archive.read(meansUpperName),
            meansUpperName);

        const ImageRGBA scalesImage = decodeWebP(
            archive.read(scalesName),
            scalesName);

        const ImageRGBA quaternionsImage = decodeWebP(
            archive.read(quaternionsName),
            quaternionsName);

        const ImageRGBA sh0Image = decodeWebP(
            archive.read(sh0Name),
            sh0Name);

        ImageRGBA shNCentroidsImage;
        ImageRGBA shNLabelsImage;
        if (decodeHigherSH) {
            shNCentroidsImage = decodeWebP(
                archive.read(shNCentroidsName),
                shNCentroidsName);
            shNLabelsImage = decodeWebP(
                archive.read(shNLabelsName),
                shNLabelsName);
        }

        validateMatchingImage(
            meansLower,
            meansUpper,
            meansUpperName);

        validateMatchingImage(
            meansLower,
            scalesImage,
            scalesName);

        validateMatchingImage(
            meansLower,
            quaternionsImage,
            quaternionsName);

        validateMatchingImage(
            meansLower,
            sh0Image,
            sh0Name);

        if (decodeHigherSH) {
            validateMatchingImage(
                meansLower,
                shNLabelsImage,
                shNLabelsName);
            // SOG v2 stores 15 RGB higher-order coefficients per centroid:
            // 3 for SH1, 8 for SH2, and 15 for SH3 (SH0 is separate).
            if (shNCentroidsImage.pixelCount() < 15) {
                throw std::runtime_error("SH centroid image is too small.");
            }
        }

        if (output.sourceCount
            > meansLower.pixelCount()) {
            throw std::runtime_error(
                "SOG count exceeds property-image capacity.");
        }

        output.imageDecodeSeconds =
            secondsBetween(
                imageStart,
                Clock::now());

        const auto indices = deterministicIndices(
            output.sourceCount,
            options.previewPercentage);

        output.displayedCount = indices.size();

        output.sourceIndices.reserve(
            output.displayedCount);

        output.positions.reserve(
            output.displayedCount);

        output.scales.reserve(
            output.displayedCount);

        output.orientations.reserve(
            output.displayedCount);

        output.opacities.reserve(
            output.displayedCount);

        const std::size_t coefficientsPerSplat =
            static_cast<std::size_t>(
                (requestedSHDegree + 1) * (requestedSHDegree + 1));
        output.sphericalHarmonics.reserve(
            output.displayedCount * coefficientsPerSplat);

        const auto propertyStart = Clock::now();

        bool firstExtent = true;

        for (const std::size_t index : indices) {
            const Vec3f position = decodePosition(
                meansLower.pixel(index),
                meansUpper.pixel(index),
                meansMinimum,
                meansMaximum);

            const Vec3f scale = decodeScale(
                scalesImage.pixel(index),
                scaleCodebook);

            if (!insideCameraFrustum(position, scale, options)) {
                continue;
            }

            const Quatf orientation =
                decodeQuaternion(
                    quaternionsImage.pixel(index));

            const std::uint8_t* sh0Pixel =
                sh0Image.pixel(index);

            const Vec3f dc{
                sh0Codebook[sh0Pixel[0]],
                sh0Codebook[sh0Pixel[1]],
                sh0Codebook[sh0Pixel[2]]
            };

            const float opacity =
                static_cast<float>(sh0Pixel[3])
                * kInverse255;

            if (!finiteVec3(position)
                || !finiteVec3(scale)
                || !finiteVec3(dc)
                || !std::isfinite(opacity)) {
                throw std::runtime_error(
                    "Decoded data contains non-finite values.");
            }

            if (!(scale.x > 0.0f)
                || !(scale.y > 0.0f)
                || !(scale.z > 0.0f)) {
                throw std::runtime_error(
                    "Decoded scale is not positive.");
            }

            output.positions.push_back(position);
            output.sourceIndices.push_back(index);
            output.scales.push_back(scale);
            output.orientations.push_back(orientation);
            output.opacities.push_back(opacity);

            // Coefficients are particle-major: SH0 followed by the selected
            // prefix of the 15 higher-order coefficients.
            output.sphericalHarmonics.push_back(dc);
            if (decodeHigherSH) {
                const std::uint8_t* label = shNLabelsImage.pixel(index);
                const std::size_t centroidIndex =
                    static_cast<std::size_t>(label[0])
                    | (static_cast<std::size_t>(label[1]) << 8);
                const std::size_t centroidBase = centroidIndex * 15;
                const std::size_t higherCoefficientCount =
                    coefficientsPerSplat - 1;
                if (centroidBase + higherCoefficientCount
                    > shNCentroidsImage.pixelCount()) {
                    throw std::runtime_error(
                        "SH label references a centroid outside the image.");
                }
                for (std::size_t coefficient = 0;
                     coefficient < higherCoefficientCount;
                     ++coefficient) {
                    const std::uint8_t* encoded =
                        shNCentroidsImage.pixel(centroidBase + coefficient);
                    const Vec3f decoded{
                        shNCodebook[encoded[0]],
                        shNCodebook[encoded[1]],
                        shNCodebook[encoded[2]]
                    };
                    if (!finiteVec3(decoded)) {
                        throw std::runtime_error(
                            "Decoded SH data contains non-finite values.");
                    }
                    output.sphericalHarmonics.push_back(decoded);
                }
            }

            updateExtent(
                position,
                scale,
                output.extentMin,
                output.extentMax,
                firstExtent);

            firstExtent = false;
        }

        output.displayedCount = output.positions.size();
        output.sphericalHarmonicsDegree = requestedSHDegree;

        output.propertyDecodeSeconds =
            secondsBetween(
                propertyStart,
                Clock::now());

        output.totalDecodeSeconds =
            secondsBetween(
                totalStart,
                Clock::now());

        if (output.empty()) {
            throw std::runtime_error(
                "No splats remain after preview selection.");
        }

        return true;
    }
    catch (const std::exception& exception) {
        output.clear();
        errorMessage = exception.what();
        return false;
    }
    catch (...) {
        output.clear();
        errorMessage =
            "Unknown SOG decoding failure.";
        return false;
    }
}

} // namespace GSplatTools
