# Night duty pipeline source

## Grand Theft Cluckers

The Roblox source is in `roblox/`. Use Python to generate the authored place, then use `lune run tools/package_cluckers.lua path/to/your/baseplate.rbxl path/to/authored.rbxlx path/to/output.rbxl` from that directory. Start from a Roblox baseplate you own. The packager verifies the service tree, spawn, Terrain and both compiled scripts. Use Open Cloud only with explicit IDs for your own experience. The template and credentials are not included.

## Video pipeline integration

`video-integration/` records the changed CLI and Studio handoff modules and a project recipe. These modules are integration sources, not a standalone video app. Replace recipe media paths with your own files and use an already-authorized Studio session. No account configuration or media is included.
