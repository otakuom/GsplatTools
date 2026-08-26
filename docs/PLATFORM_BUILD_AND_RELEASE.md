# GSplatTools platform builds

GSplatTools has a shared Python layer and a native Nuke plugin. The native module
must be compiled for the exact host OS, CPU architecture, and Nuke version.

| Host | Release directory | Binary |
|---|---|---|
| Windows x86_64 | `native/plugins/windows-x86_64` | `SOGImport.dll` |
| Linux x86_64 | `native/plugins/linux-x86_64` | `SOGImport.so` |
| macOS Apple silicon | `native/plugins/macos-arm64` | `SOGImport.dylib` |
| macOS Intel | `native/plugins/macos-x86_64` | `SOGImport.dylib` |
| macOS universal fallback | `native/plugins/macos-universal` | `SOGImport.dylib` |

## Rules

1. Build on the target operating system; do not cross-compile the Nuke plugin.
2. Build against the same Nuke major/minor NDK installed on the target host.
3. Test loading `SOGImport`, one SOG decode, and one SplatRender frame before
   distributing that platform artifact.
4. Do not label Linux or macOS as release-supported until that host test passes.

## Smoke test

After installation, start Nuke and confirm the Script Editor has a GSplatTools
startup message. Create **Nodes > GSplatTools > SOG Import**, load a small SOG,
connect it to `SplatRender`, and confirm a beauty frame is rendered. This is the
minimum acceptance test for each platform.
