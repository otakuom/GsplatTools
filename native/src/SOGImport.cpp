#include "SOGDecodeCache.h"
#include "SOGDecoder.h"

#include "DDImage/Hash.h"
#include "DDImage/Knobs.h"
#include "DDImage/SourceGeomOp.h"

#include "usg/base/ArrayTypes.h"
#include "usg/base/Token.h"
#include "usg/base/Value.h"
#include "usg/geom/Attribute.h"
#include "usg/geom/Layer.h"
#include "usg/geom/Prim.h"

#include <algorithm>
#include <cassert>
#include <cstdio>
#include <cstring>
#include <iomanip>
#include <memory>
#include <regex>
#include <sstream>
#include <stdexcept>
#include <string>

using namespace DD::Image;

namespace GSplatTools {
namespace {
bool setAttribute(
    usg::Prim& prim,
    const char* name,
    usg::Value::Type type,
    const usg::Value& value,
    usg::TimeVariability variability =
        usg::TimeVariability::Varying)
{
    usg::Attribute attribute =
        prim.createIntrinsicAttr(
            usg::Token(name),
            type,
            variability);

    return attribute.isValid()
        && attribute.setValue(
            value,
            fdk::defaultTimeValue());
}

// Provenance is deliberately authored as custom data, not as a renderer-facing
// splat attribute.  Future downstream tools can use it to bind to the already
// decoded source cache without adding another reader or material input.
bool setCustomAttribute(
    usg::Prim& prim,
    const char* name,
    usg::Value::Type type,
    const usg::Value& value,
    usg::TimeVariability variability = usg::TimeVariability::Uniform)
{
    usg::Attribute attribute = prim.createCustomAttr(
        usg::Token(name), type, variability);
    return attribute.isValid() && attribute.setValue(value, fdk::defaultTimeValue());
}

int mapSequenceFrame(int timelineFrame, int start, int end, int offset, int playbackMode)
{
    if (end < start) {
        std::swap(start, end);
    }
    const int requested = timelineFrame + offset;
    if (playbackMode == 1) {
        const int length = std::max(1, end - start + 1);
        int wrapped = (requested - start) % length;
        if (wrapped < 0) wrapped += length;
        return start + wrapped;
    }
    return std::clamp(requested, start, end);
}

std::string resolveSequencePath(const std::string& pattern, int frame)
{
    // Hash pattern: shot.####.sog
    const std::size_t hashStart = pattern.find('#');
    if (hashStart != std::string::npos) {
        std::size_t hashEnd = hashStart;
        while (hashEnd < pattern.size() && pattern[hashEnd] == '#') ++hashEnd;
        const int width = static_cast<int>(hashEnd - hashStart);
        std::ostringstream number;
        number << std::setfill('0') << std::setw(width) << frame;
        return pattern.substr(0, hashStart) + number.str() + pattern.substr(hashEnd);
    }

    // printf pattern: shot.%04d.sog or shot.%d.sog
    const std::regex printfToken("%0?([0-9]*)d");
    std::smatch match;
    if (std::regex_search(pattern, match, printfToken)) {
        int width = 0;
        if (match.size() > 1 && !match[1].str().empty()) {
            width = std::stoi(match[1].str());
        }
        std::ostringstream number;
        if (width > 0) number << std::setfill('0') << std::setw(width);
        number << frame;
        return match.prefix().str() + number.str() + match.suffix().str();
    }

    throw std::runtime_error(
        "Sequence is enabled, but the SOG File has no #### or %04d frame token.");
}

} // namespace

class SOGImport final : public SourceGeomOp
{
public:
    static constexpr const char* kClassName =
        "SOGImport";

    class Engine final : public SourceEngine
    {
    public:
        explicit Engine(GeomOpNode* parent)
            : SourceEngine(parent)
        {
        }

        void createPrims(
            usg::GeomSceneContext& context,
            const usg::Path& path) override
        {
            std::fprintf(
                stderr,
                "[GSplatTools] createPrims entered | geometry=%d\n",
                context.doGeometryProcessing() ? 1 : 0);
            std::fflush(stderr);

            if (!context.doGeometryProcessing()) {
                std::fprintf(
                    stderr,
                    "[GSplatTools] createPrims skipped: geometry processing disabled\n");
                std::fflush(stderr);
                return;
            }

            SOGImport* node =
                static_cast<SOGImport*>(
                    sourceGeomOp());

            std::shared_ptr<const SOGData> decodedData;
            bool cacheHit = false;
            std::string decodeError;

            if (!node->decode(decodedData, cacheHit, decodeError)) {
                std::fprintf(
                    stderr,
                    "[GSplatTools] decode failed: %s\n",
                    decodeError.c_str());
                std::fflush(stderr);

                sourceGeomOp()->error(
                    (
                        "SOGImport: "
                        + decodeError
                    ).c_str());

                return;
            }

            const SOGData& data = *decodedData;

            if (cacheHit) {
                std::fprintf(
                    stderr,
                    "[GSplatTools] decode cache hit | displayed=%zu source=%zu\n",
                    data.displayedCount,
                    data.sourceCount);
            }
            else {
                std::fprintf(
                    stderr,
                    "[GSplatTools] decode passed | displayed=%zu source=%zu time=%.3f s\n",
                    data.displayedCount,
                    data.sourceCount,
                    data.totalDecodeSeconds);
            }
            std::fflush(stderr);

            usg::LayerRef layer = editLayer();

            if (!layer) {
                sourceGeomOp()->error(
                    "SOGImport: no editable USD layer.");
                return;
            }

            layer->setUpAxis(usg::Token("Y"));
            layer->setMetersPerUnit(1.0);

            usg::Prim splat =
                usg::Prim::defineInLayer(
                    layer,
                    path,
                    usg::Token(
                        "ParticleField3DGaussianSplat"));

            if (!splat.isValid()) {
                std::fprintf(
                    stderr,
                    "[GSplatTools] prim creation failed\n");
                std::fflush(stderr);

                sourceGeomOp()->error(
                    "SOGImport: could not create "
                    "the native splat prim.");

                return;
            }

            std::fprintf(
                stderr,
                "[GSplatTools] native splat prim created\n");
            std::fflush(stderr);

            usg::Vec3fArray positions;
            usg::Vec3fArray scales;
            usg::QuatfArray orientations;
            usg::FloatArray opacities;
            usg::Vec3fArray sphericalHarmonics;
            usg::Vec3fArray extent;

            positions.reserve(data.displayedCount);
            scales.reserve(data.displayedCount);
            orientations.reserve(data.displayedCount);
            opacities.reserve(data.displayedCount);

            sphericalHarmonics.reserve(
                data.sphericalHarmonics.size());

            const float scaleMultiplier =
                std::max(
                    0.0f,
                    static_cast<float>(node->scaleMultiplier_));

            const float opacityMultiplier =
                static_cast<float>(
                    node->opacityMultiplier_);

            for (std::size_t index = 0;
                 index < data.displayedCount;
                 ++index) {
                const Vec3f& position =
                    data.positions[index];

                const Vec3f& scale =
                    data.scales[index];

                const Quatf& orientation =
                    data.orientations[index];

                positions.emplace_back(
                    position.x,
                    position.y,
                    position.z);

                scales.emplace_back(
                    scale.x * scaleMultiplier,
                    scale.y * scaleMultiplier,
                    scale.z * scaleMultiplier);

                orientations.emplace_back(
                    orientation.w,
                    orientation.x,
                    orientation.y,
                    orientation.z);

                opacities.push_back(
                    std::clamp(
                        data.opacities[index]
                            * opacityMultiplier,
                        0.0f,
                        1.0f));
            }

            const std::size_t coefficientsPerSplat =
                static_cast<std::size_t>(
                    (data.sphericalHarmonicsDegree + 1)
                    * (data.sphericalHarmonicsDegree + 1));
            for (std::size_t index = 0; index < data.displayedCount; ++index) {
                const std::size_t coefficientStart = index * coefficientsPerSplat;
                for (std::size_t coefficient = 0;
                     coefficient < coefficientsPerSplat;
                     ++coefficient) {
                    const Vec3f& value = data.sphericalHarmonics[coefficientStart + coefficient];
                    sphericalHarmonics.emplace_back(value.x, value.y, value.z);
                }
            }

            // Recompute the authored extent from positions and scaled radii.
            // Scaling Gaussian radii must not scale the point cloud itself.
            Vec3f authoredMin{};
            Vec3f authoredMax{};
            bool firstAuthoredExtent = true;

            for (std::size_t index = 0; index < data.displayedCount; ++index) {
                const Vec3f& position = data.positions[index];
                const Vec3f& scale = data.scales[index];
                const Vec3f scaledRadius{
                    scale.x * scaleMultiplier,
                    scale.y * scaleMultiplier,
                    scale.z * scaleMultiplier
                };
                const Vec3f itemMin{
                    position.x - scaledRadius.x,
                    position.y - scaledRadius.y,
                    position.z - scaledRadius.z
                };
                const Vec3f itemMax{
                    position.x + scaledRadius.x,
                    position.y + scaledRadius.y,
                    position.z + scaledRadius.z
                };

                if (firstAuthoredExtent) {
                    authoredMin = itemMin;
                    authoredMax = itemMax;
                    firstAuthoredExtent = false;
                }
                else {
                    authoredMin.x = std::min(authoredMin.x, itemMin.x);
                    authoredMin.y = std::min(authoredMin.y, itemMin.y);
                    authoredMin.z = std::min(authoredMin.z, itemMin.z);
                    authoredMax.x = std::max(authoredMax.x, itemMax.x);
                    authoredMax.y = std::max(authoredMax.y, itemMax.y);
                    authoredMax.z = std::max(authoredMax.z, itemMax.z);
                }
            }

            extent.emplace_back(
                authoredMin.x,
                authoredMin.y,
                authoredMin.z);

            extent.emplace_back(
                authoredMax.x,
                authoredMax.y,
                authoredMax.z);

            const bool success =
                setAttribute(
                    splat,
                    "extent",
                    usg::Value::Float3Array,
                    usg::Value(extent))
                &&
                setAttribute(
                    splat,
                    "positions",
                    usg::Value::Point3fArray,
                    usg::Value(positions))
                &&
                setAttribute(
                    splat,
                    "orientations",
                    usg::Value::QuatfArray,
                    usg::Value(orientations))
                &&
                setAttribute(
                    splat,
                    "scales",
                    usg::Value::Float3Array,
                    usg::Value(scales))
                &&
                setAttribute(
                    splat,
                    "opacities",
                    usg::Value::FloatArray,
                    usg::Value(opacities))
                &&
                setAttribute(
                    splat,
                    "radiance:sphericalHarmonicsCoefficients",
                    usg::Value::Float3Array,
                    usg::Value(sphericalHarmonics))
                &&
                setAttribute(
                    splat,
                    "radiance:sphericalHarmonicsDegree",
                    usg::Value::Int,
                    usg::Value(
                        data.sphericalHarmonicsDegree),
                    usg::TimeVariability::Uniform)
                &&
                setCustomAttribute(
                    splat,
                    "gsplat:sourcePath",
                    usg::Value::String,
                    usg::Value(node->filename_),
                    usg::TimeVariability::Uniform);

            if (!success) {
                std::fprintf(
                    stderr,
                    "[GSplatTools] attribute authoring failed\n");
                std::fflush(stderr);

                sourceGeomOp()->error(
                    "SOGImport: native splat "
                    "attribute authoring failed.");

                return;
            }

            std::fprintf(
                stderr,
                "[GSplatTools] attribute authoring passed | positions=%zu SH=%zu\n",
                data.positions.size(),
                data.sphericalHarmonics.size());
            std::fflush(stderr);
        }
    };

    explicit SOGImport(Node* node)
        : SourceGeomOp(
            node,
            BuildEngine<Engine>())
        , decodeCache_(SOGDecodeCache::create(this))
    {
    }

    ~SOGImport() override
    {
        delete decodeCache_;
    }

    const char* Class() const override
    {
        return kClassName;
    }

    const char* node_help() const override
    {
        return
            "Imports bundled SOG v2 Gaussian splats "
            "into Nuke 17's native Hydra scene.";
    }

    void knobs(Knob_Callback callback) override
    {
        SourceGeomOp::knobs(callback);

        // Artist-facing native controls. Keep this spaced label distinct from
        // SourceGeomOp's base "SOGImport" path/parent tab.
        Tab_knob(
            callback,
            0,
            "SOG Import");

        File_knob(
            callback,
            &filename_,
            "file",
            "SOG File");

        Bool_knob(callback, &sequenceEnabled_, "sequence_enabled", "Sequence");
        String_knob(callback, &sequencePattern_, "sequence_pattern", "Sequence Pattern");
        Int_knob(callback, &sequenceFrame_, "sequence_frame", "Sequence Frame");
        Int_knob(callback, &sequenceStart_, "sequence_start", "Start");
        Int_knob(callback, &sequenceEnd_, "sequence_end", "End");
        Int_knob(callback, &sequenceOffset_, "sequence_offset", "Frame Offset");
        static const char* playbackModes[] = {"Hold", "Loop", nullptr};
        Enumeration_knob(
            callback,
            &sequencePlaybackMode_,
            playbackModes,
            "sequence_playback",
            "Playback");

        Double_knob(
            callback,
            &previewPercentage_,
            "preview_percentage",
            "Preview %");

        Bool_knob(
            callback,
            &fullQuality_,
            "full_quality",
            "Full Quality");

        Int_knob(
            callback,
            &shDegree_,
            "sh_degree",
            "SH Level");

        Double_knob(
            callback,
            &scaleMultiplier_,
            "scale_multiplier",
            "Scale");

        Double_knob(
            callback,
            &opacityMultiplier_,
            "opacity_multiplier",
            "Opacity");

        VSpacer(callback, 8);
        Divider(callback);
        VSpacer(callback, 6);

        Named_Text_knob(
            callback,
            "gsplat_release_info",
            "",
            "GSplatTools — SOGImport v0.6.3");

        Named_Text_knob(
            callback,
            "gsplat_release_docs",
            "",
            "Open Nuke User Guide");

        VSpacer(callback, 6);

        Tab_knob(callback, 0, "Camera Culling");
        Bool_knob(callback, &cameraCulling_, "camera_culling", "Enable");
        Double_knob(callback, &cameraPosition_[0], "cull_camera_tx", "Camera X");
        Double_knob(callback, &cameraPosition_[1], "cull_camera_ty", "Camera Y");
        Double_knob(callback, &cameraPosition_[2], "cull_camera_tz", "Camera Z");
        Double_knob(callback, &cameraRotation_[0], "cull_camera_rx", "Rotate X");
        Double_knob(callback, &cameraRotation_[1], "cull_camera_ry", "Rotate Y");
        Double_knob(callback, &cameraRotation_[2], "cull_camera_rz", "Rotate Z");
        Double_knob(callback, &cameraFocalLength_, "cull_focal", "Focal Length");
        Double_knob(callback, &cameraHorizontalAperture_, "cull_haperture", "Horizontal Aperture");
        Double_knob(callback, &cameraAspect_, "cull_aspect", "Aspect");
        Double_knob(callback, &cameraNear_, "cull_near", "Near");
        Double_knob(callback, &cameraFar_, "cull_far", "Far");
        Double_knob(callback, &cameraPadding_, "cull_padding", "Padding");

        Tab_knob(
            callback,
            0,
            "Display");

        SourceGeomOp::addDisplayOptionsKnobs(
            callback);
    }

    void append(Hash& hash) override
    {
        SourceGeomOp::append(hash);

        hash.append(
            filename_ != nullptr
                ? filename_
                : "");

        hash.append(sequenceEnabled_ ? 1 : 0);
        hash.append(sequencePattern_ != nullptr ? sequencePattern_ : "");
        hash.append(sequenceFrame_);
        hash.append(sequenceStart_);
        hash.append(sequenceEnd_);
        hash.append(sequenceOffset_);
        hash.append(sequencePlaybackMode_);
        hash.append(previewPercentage_);
        hash.append(fullQuality_ ? 1 : 0);
        hash.append(shDegree_);
        hash.append(scaleMultiplier_);
        hash.append(opacityMultiplier_);
        hash.append(cameraCulling_ ? 1 : 0);
        for (double value : cameraPosition_) hash.append(value);
        for (double value : cameraRotation_) hash.append(value);
        hash.append(cameraFocalLength_);
        hash.append(cameraHorizontalAperture_);
        hash.append(cameraAspect_);
        hash.append(cameraNear_);
        hash.append(cameraFar_);
        hash.append(cameraPadding_);
    }

    bool decode(
        std::shared_ptr<const SOGData>& data,
        bool& cacheHit,
        std::string& error,
        bool forceFullQuality = false,
        bool ignoreCameraCulling = false)
    {
        if (!sequenceEnabled_
            && (filename_ == nullptr || filename_[0] == '\0')) {
            error = "Select a .sog file.";
            return false;
        }

        std::string resolvedFilename = filename_ != nullptr ? filename_ : "";
        int resolvedFrame = sequenceFrame_;
        if (sequenceEnabled_) {
            if (sequencePattern_ == nullptr || sequencePattern_[0] == '\0') {
                error = "Sequence is enabled, but Sequence Pattern is empty.";
                return false;
            }
            resolvedFilename = sequencePattern_;
            resolvedFrame = mapSequenceFrame(
                sequenceFrame_,
                sequenceStart_,
                sequenceEnd_,
                sequenceOffset_,
                sequencePlaybackMode_);
            try {
                resolvedFilename = resolveSequencePath(resolvedFilename, resolvedFrame);
            }
            catch (const std::exception& exception) {
                error = exception.what();
                return false;
            }
            std::fprintf(
                stderr,
                "[GSplatTools] sequence | timeline=%d resolved=%d file=%s\n",
                sequenceFrame_,
                resolvedFrame,
                resolvedFilename.c_str());
            std::fflush(stderr);
        }

        SOGDecodeOptions options;

        options.previewPercentage =
            forceFullQuality || fullQuality_
                ? 100.0
                : std::clamp(
                    previewPercentage_,
                    1.0,
                    100.0);

        options.sphericalHarmonicsDegree =
            std::clamp(shDegree_, 0, 3);
        options.cameraCulling = ignoreCameraCulling ? false : cameraCulling_;
        for (int axis = 0; axis < 3; ++axis) {
            options.cameraPosition[axis] = cameraPosition_[axis];
            options.cameraRotation[axis] = cameraRotation_[axis];
        }
        options.cameraFocalLength = std::max(1.0e-6, cameraFocalLength_);
        options.cameraHorizontalAperture = std::max(1.0e-6, cameraHorizontalAperture_);
        options.cameraAspect = std::max(1.0e-6, cameraAspect_);
        options.cameraNear = std::max(0.0, cameraNear_);
        options.cameraFar = std::max(options.cameraNear + 1.0e-6, cameraFar_);
        options.cameraPadding = std::max(0.0, cameraPadding_);

        return decodeCache_->acquire(
            resolvedFilename,
            options,
            decoder_,
            data,
            cacheHit,
            error);
    }

    static Op* Build(Node* node)
    {
        return new SOGImport(node);
    }

private:
    const char* filename_ = nullptr;
    const char* sequencePattern_ = nullptr;

    bool sequenceEnabled_ = false;
    int sequenceFrame_ = 1;
    int sequenceStart_ = 1;
    int sequenceEnd_ = 100;
    int sequenceOffset_ = 0;
    int sequencePlaybackMode_ = 0;

    double previewPercentage_ = 20.0;
    bool fullQuality_ = false;
    int shDegree_ = 0;
    double scaleMultiplier_ = 1.0;
    double opacityMultiplier_ = 1.0;

    bool cameraCulling_ = false;
    double cameraPosition_[3] {0.0, 0.0, 0.0};
    double cameraRotation_[3] {0.0, 0.0, 0.0};
    double cameraFocalLength_ = 50.0;
    double cameraHorizontalAperture_ = 24.576;
    double cameraAspect_ = 1.7777777778;
    double cameraNear_ = 0.1;
    double cameraFar_ = 10000.0;
    double cameraPadding_ = 0.1;

    SOGDecoder decoder_;
    SOGDecodeCache* decodeCache_ = nullptr;

    static const GeomOp::Description description;
};

const GeomOp::Description SOGImport::description(
    SOGImport::kClassName,
    SOGImport::Build);

} // namespace GSplatTools
