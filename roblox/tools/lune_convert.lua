-- Convert a Roblox place between formats: rbxlx (XML) <-> rbxl (binary).
-- Open Cloud's place-versions publish endpoint rejects XML streams with
-- "Invalid Content stream", so XML builds must be converted before upload.
--   lune run tools/lune_convert.lua out/super_dash.rbxlx out/super_dash.rbxl
local fs = require("@lune/fs")
local roblox = require("@lune/roblox")
local process = require("@lune/process")

local input, output = process.args[1], process.args[2]
if not input or not output then
	print("usage: lune run tools/lune_convert.lua <in.rbxl|in.rbxlx> <out.rbxl>")
	process.exit(2)
end

local dm = roblox.deserializePlace(fs.readFile(input))
fs.writeFile(output, roblox.serializePlace(dm))
print(string.format("converted %s -> %s (%d bytes)", input, output, #fs.readFile(output)))
