#pragma once

#include <cstddef>
#include <string>
#include <vector>

namespace GSplatTools {

struct Vec3f
{
    float x = 0.0f;
    float y = 0.0f;
    float z = 0.0f;
};

struct Quatf
{
    float w = 1.0f;
    float x = 0.0f;
    float y = 0.0f;
    float z = 0.0f;
};

struct SOGData
{
    int version = 0;
    std::string generator;

    std::size_t sourceCount = 0;
    std::size_t displayedCount = 0;

    // Original SOG particle indices for every decoded/displayed splat. These
    // stay stable when deterministic preview sampling or camera culling changes
    // the displayed subset, and are the identity basis for native Viewer picks.
    std::vector<std::size_t> sourceIndices;

    std::vector<Vec3f> positions;
    std::vector<Vec3f> scales;
    std::vector<Quatf> orientations;
    std::vector<float> opacities;

    // Particle-major SH vectors.
    // Degree zero has one Vec3f per splat.
    std::vector<Vec3f> sphericalHarmonics;
    int sphericalHarmonicsDegree = 0;

    Vec3f extentMin;
    Vec3f extentMax;

    double archiveReadSeconds = 0.0;
    double imageDecodeSeconds = 0.0;
    double propertyDecodeSeconds = 0.0;
    double totalDecodeSeconds = 0.0;

    void clear()
    {
        *this = SOGData{};
    }

    bool empty() const
    {
        return positions.empty();
    }
};

struct SOGDecodeOptions
{
    double previewPercentage = 100.0;
    // Requested native spherical-harmonics degree: 0, 1, 2, or 3.
    int sphericalHarmonicsDegree = 0;

    // Optional camera-frustum culling. Nuke cameras look down local -Z.
    bool cameraCulling = false;
    double cameraPosition[3] {0.0, 0.0, 0.0};
    double cameraRotation[3] {0.0, 0.0, 0.0}; // XYZ degrees
    double cameraFocalLength = 50.0;
    double cameraHorizontalAperture = 24.576;
    double cameraAspect = 1.7777777778;
    double cameraNear = 0.1;
    double cameraFar = 10000.0;
    double cameraPadding = 0.1;
};

} // namespace GSplatTools
