cmake_minimum_required(VERSION 3.20 FATAL_ERROR)
project(GSplatTools VERSION 0.6.3 LANGUAGES C CXX)

# Allows older dependency CMake files to configure under newer CMake.
set(CMAKE_POLICY_VERSION_MINIMUM 3.5)
if(POLICY CMP0144)
    cmake_policy(SET CMP0144 NEW)
endif()

if(WIN32)
    set(_GSPLAT_DEFAULT_NUKE_ROOT "C:/Program Files/Nuke17.1v1")
elseif(APPLE)
    set(_GSPLAT_DEFAULT_NUKE_ROOT "/Applications/Nuke 17.0v1/Nuke 17.0v1.app/Contents/MacOS")
else()
    set(_GSPLAT_DEFAULT_NUKE_ROOT "/usr/local/Nuke 17.0v1")
endif()

set(
    NUKE_ROOT
    "${_GSPLAT_DEFAULT_NUKE_ROOT}"
    CACHE PATH
    "Nuke installation root (must match the host OS and Nuke version)"
)

if(WIN32)
    file(GLOB _GSPLAT_NUKE_EXECUTABLES "${NUKE_ROOT}/Nuke[0-9]*.exe")
    list(LENGTH _GSPLAT_NUKE_EXECUTABLES _GSPLAT_NUKE_EXECUTABLE_COUNT)
    if(_GSPLAT_NUKE_EXECUTABLE_COUNT GREATER 0)
        list(GET _GSPLAT_NUKE_EXECUTABLES 0 _GSPLAT_NUKE_EXECUTABLE)
    else()
        set(_GSPLAT_NUKE_EXECUTABLE "${NUKE_ROOT}/Nuke.exe")
    endif()
elseif(APPLE)
    file(GLOB _GSPLAT_NUKE_EXECUTABLES "${NUKE_ROOT}/Nuke [0-9]*")
    list(GET _GSPLAT_NUKE_EXECUTABLES 0 _GSPLAT_NUKE_EXECUTABLE)
else()
    file(GLOB _GSPLAT_NUKE_EXECUTABLES "${NUKE_ROOT}/Nuke [0-9]*")
    list(GET _GSPLAT_NUKE_EXECUTABLES 0 _GSPLAT_NUKE_EXECUTABLE)
endif()

if(NOT EXISTS "${_GSPLAT_NUKE_EXECUTABLE}")
    message(FATAL_ERROR
        "Nuke was not found at NUKE_ROOT: ${NUKE_ROOT}. Expected: ${_GSPLAT_NUKE_EXECUTABLE}"
    )
endif()

list(PREPEND CMAKE_PREFIX_PATH "${NUKE_ROOT}")

if(MSVC)
    add_compile_definitions(
        HAVE_SNPRINTF
        NOMINMAX
        _USE_MATH_DEFINES
    )

    add_compile_options(
        /EHsc
        /W3
    )
endif()

include(FetchContent)

# Prevent dependency projects from building samples, tools, and installers.
set(BUILD_SHARED_LIBS OFF CACHE BOOL "" FORCE)
set(BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)
set(BUILD_FUZZERS OFF CACHE BOOL "" FORCE)
set(INSTALL_PROJECT OFF CACHE BOOL "" FORCE)

# ---------------------------------------------------------------------------
# JSON
# ---------------------------------------------------------------------------

FetchContent_Declare(
    nlohmann_json
    URL
    https://github.com/nlohmann/json/releases/download/v3.12.0/json.tar.xz
    DOWNLOAD_EXTRACT_TIMESTAMP TRUE
)

FetchContent_MakeAvailable(nlohmann_json)

# ---------------------------------------------------------------------------
# WebP
# ---------------------------------------------------------------------------

set(WEBP_BUILD_ANIM_UTILS OFF CACHE BOOL "" FORCE)
set(WEBP_BUILD_CWEBP OFF CACHE BOOL "" FORCE)
set(WEBP_BUILD_DWEBP OFF CACHE BOOL "" FORCE)
set(WEBP_BUILD_GIF2WEBP OFF CACHE BOOL "" FORCE)
set(WEBP_BUILD_IMG2WEBP OFF CACHE BOOL "" FORCE)
set(WEBP_BUILD_VWEBP OFF CACHE BOOL "" FORCE)
set(WEBP_BUILD_WEBPINFO OFF CACHE BOOL "" FORCE)
set(WEBP_BUILD_WEBPMUX OFF CACHE BOOL "" FORCE)
set(WEBP_BUILD_EXTRAS OFF CACHE BOOL "" FORCE)
set(WEBP_BUILD_LIBWEBPMUX OFF CACHE BOOL "" FORCE)
set(WEBP_BUILD_WEBP_JS OFF CACHE BOOL "" FORCE)

FetchContent_Declare(
    libwebp
    GIT_REPOSITORY
    https://github.com/webmproject/libwebp.git
    GIT_TAG v1.5.0
    GIT_SHALLOW TRUE
)

FetchContent_MakeAvailable(libwebp)

# ---------------------------------------------------------------------------
# miniz
# ---------------------------------------------------------------------------

set(BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)
set(BUILD_FUZZERS OFF CACHE BOOL "" FORCE)
set(INSTALL_PROJECT OFF CACHE BOOL "" FORCE)
set(AMALGAMATE_SOURCES OFF CACHE BOOL "" FORCE)
set(BUILD_HEADER_ONLY OFF CACHE BOOL "" FORCE)

FetchContent_Declare(
    miniz
    GIT_REPOSITORY
    https://github.com/richgel999/miniz.git
    GIT_TAG 3.0.2
    GIT_SHALLOW TRUE
)

FetchContent_MakeAvailable(miniz)

# ---------------------------------------------------------------------------
# Nuke plugin
# ---------------------------------------------------------------------------

find_package(
    Nuke
    CONFIG
    REQUIRED
    PATHS "${NUKE_ROOT}/cmake"
    NO_DEFAULT_PATH
)

add_nuke_plugin(
    SOGImport
    src/SOGImport.cpp
    src/SOGDecodeCache.cpp
    src/SOGDecodeCache.h
    src/SOGDecoder.cpp
    src/SOGDecoder.h
    src/SOGData.h
)

target_include_directories(
    SOGImport
    PRIVATE
    "${miniz_SOURCE_DIR}"
    "${miniz_BINARY_DIR}"
    "${libwebp_SOURCE_DIR}/src"
)

target_link_libraries(
    SOGImport
    PRIVATE
    nlohmann_json::nlohmann_json
    webp
    miniz
)

target_compile_features(
    SOGImport
    PRIVATE
    cxx_std_17
)

target_compile_definitions(
    SOGImport
    PRIVATE
    FN_EXAMPLE_PLUGIN
)

# Keep the Nuke plugin artifact convention on every host, while allowing release
# packaging to collect it into native/plugins/<platform>.
set_target_properties(SOGImport PROPERTIES PREFIX "")
