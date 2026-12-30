"""Build a Roblox place (.rbxlx) from a small spec.

Roblox place files are plain XML, so a place can be generated without Studio:
Workspace parts, a spawn, server scripts and client scripts are all just Items
with properties. This produces something Studio can open and that the Open
Cloud places/versions endpoint accepts.

Usage:
    python build_place.py --name "Super Dash Arena" --out out/super_dash.rbxlx
    python build_place.py --name X --game grow --out out/grow.rbxlx
"""
import argparse
import json
import os
from pathlib import Path
import xml.etree.ElementTree as ET
from xml.dom import minidom

REF = 0


def next_ref():
    global REF
    REF += 1
    return "RBX%d" % REF


def item(parent, cls, props=None):
    it = ET.SubElement(parent, "Item", {"class": cls, "referent": next_ref()})
    if props:
        for tag, name, value in props:
            el = ET.SubElement(it, "Properties")
            prop = ET.SubElement(el, "Properties")
            el.remove(prop)
            p = ET.SubElement(it, "Properties") if False else None
    return it


def add_item(parent, cls, prop_writer=None):
    it = ET.SubElement(parent, "Item", {"class": cls, "referent": next_ref()})
    props = ET.SubElement(it, "Properties")
    if prop_writer:
        prop_writer(props)
    return it


def prop_str(props, name, value):
    el = ET.SubElement(props, "string", {"name": name})
    el.text = value


def prop_bool(props, name, value):
    el = ET.SubElement(props, "bool", {"name": name})
    el.text = "true" if value else "false"


def prop_float(props, name, value):
    el = ET.SubElement(props, "float", {"name": name})
    el.text = repr(float(value))


def prop_token(props, name, value):
    el = ET.SubElement(props, "token", {"name": name})
    el.text = value


def prop_cframe(props, name, x, y, z, rotation=(1, 0, 0, 0, 1, 0, 0, 0, 1)):
    el = ET.SubElement(props, "CoordinateFrame", {"name": name})
    for k, v in (("X", x), ("Y", y), ("Z", z)):
        ET.SubElement(el, k).text = repr(float(v))
    for i, value in enumerate(rotation):
        ET.SubElement(el, f"R{i // 3}{i % 3}").text = str(value)


def prop_vector(props, name, x, y, z):
    el = ET.SubElement(props, "Vector3", {"name": name})
    for k, v in (("X", x), ("Y", y), ("Z", z)):
        ET.SubElement(el, k).text = repr(float(v))


def prop_color(props, name, r, g, b):
    el = ET.SubElement(props, "Color3uint8", {"name": name})
    el.set("name", name)
    val = (int(r * 255) << 16) | (int(g * 255) << 8) | int(b * 255)
    el.text = str(val)


def part(parent, name, x, y, z, sx, sy, sz, colour=(0.4, 0.6, 0.9)):
    def w(p):
        prop_str(p, "Name", name)
        prop_cframe(p, "CFrame", x, y, z)
        prop_vector(p, "size", sx, sy, sz)
        prop_bool(p, "Anchored", True)
        pad = ET.SubElement(p, "int", {"name": "brickColor"})
        pad.text = "194"
    return add_item(parent, "Part", w)


def script(parent, name, source, cls="Script"):
    def w(p):
        prop_str(p, "Name", name)
        src = ET.SubElement(p, "ProtectedString", {"name": "Source"})
        src.text = source
    return add_item(parent, cls, w)


SERVER_SRC = r"""
local Players = game:GetService("Players")
local SS = game:GetService("ServerStorage")

local COIN_VALUE = 5
local coinsFolder = Instance.new("Folder")
coinsFolder.Name = "Coins"
coinsFolder.Parent = workspace

local function spawnCoin(pos)
	local c = Instance.new("Part")
	c.Name = "Coin"
	c.Shape = Enum.PartType.Ball
	c.Size = Vector3.new(2, 2, 2)
	c.Position = pos
	c.Anchored = true
	c.CanCollide = false
	c.Material = Enum.Material.Neon
	c.Color = Color3.fromRGB(255, 200, 0)
	c.Parent = coinsFolder
	return c
end

for i = 1, 24 do
	local a = (i / 24) * math.pi * 2
	spawnCoin(Vector3.new(math.cos(a) * 28, 4, math.sin(a) * 28))
end

coinsFolder.ChildAdded:Connect(function(co)
	co.Touched:Connect(function(hit)
		local hum = hit.Parent and hit.Parent:FindFirstChildOfClass("Humanoid")
		if not hum then return end
		local plr = Players:GetPlayerFromCharacter(hit.Parent)
		if not plr then return end
		plr.leaderstats.Coins.Value += COIN_VALUE
		co:Destroy()
		task.delay(6, function() spawnCoin(Vector3.new(math.random(-26, 26), 4, math.random(-26, 26))) end)
	end)
end)

Players.PlayerAdded:Connect(function(plr)
	local stats = Instance.new("Folder")
	stats.Name = "leaderstats"
	stats.Parent = plr
	local coins = Instance.new("IntValue")
	coins.Name = "Coins"
	coins.Value = 0
	coins.Parent = stats
	local power = Instance.new("StringValue")
	power.Name = "Power"
	power.Value = "Dash (Q) + Aura (E)"
	power.Parent = plr
end)
"""

CLIENT_SRC = r"""
-- Superpowers for the local character: dash on Q, aura on E, double jump on space.
local UIS = game:GetService("UserInputService")
local plr = game.Players.LocalPlayer
local char = plr.Character or plr.CharacterAdded:Wait()
local hum = char:WaitForChild("Humanoid")

local dashCooldown = 0
local auraOn = false
local auraLight = Instance.new("PointLight")
auraLight.Brightness = 0
auraLight.Range = 18
auraLight.Color = Color3.fromRGB(120, 220, 255)

local function refresh()
	char = plr.Character or char
	hum = char:WaitForChild("Humanoid")
	local hrp = char:WaitForChild("HumanoidRootPart")
	auraLight.Parent = hrp
end
plr.CharacterAdded:Connect(function()
	task.wait(1)
	refresh()
end)
refresh()

UIS.InputBegan:Connect(function(input, processed)
	if processed then return end
	if input.KeyCode == Enum.KeyCode.Q and os.clock() > dashCooldown then
		dashCooldown = os.clock() + 2
		local hrp = char and char:FindFirstChild("HumanoidRootPart")
		if hrp then
			local dir = hrp.CFrame.LookVector
			hrp.AssemblyLinearVelocity = dir * 140 + Vector3.new(0, 30, 0)
		end
	elseif input.KeyCode == Enum.KeyCode.E then
		auraOn = not auraOn
		auraLight.Brightness = auraOn and 3 or 0
		if auraOn and hum then
			hum.WalkSpeed = 34
			hum.JumpPower = 90
		elseif hum then
			hum.WalkSpeed = 16
			hum.JumpPower = 50
		end
	end
end)

-- triple jump while the aura is on
local jumps = 0
hum.StateChanged:Connect(function(_, new)
	if new == Enum.HumanoidStateType.Landed then
		jumps = 0
	end
end)
UIS.JumpRequest:Connect(function()
	if auraOn and jumps < 2 then
		jumps += 1
		local hrp = char and char:FindFirstChild("HumanoidRootPart")
		if hrp then
			hrp.AssemblyLinearVelocity = Vector3.new(
				hrp.AssemblyLinearVelocity.X, 95, hrp.AssemblyLinearVelocity.Z)
		end
	end
end)
"""


def cluckers_landmarks(parent):
    assets = json.loads(Path(__file__).with_name("assets.json").read_text(encoding="utf-8"))
    asset = assets["roostCrest"]
    mesh_id, initial = asset["meshAssetId"], asset["initialSize"]
    if not mesh_id.isascii() or not mesh_id.isdecimal():
        raise ValueError("Roost Crest requires a valid Roblox mesh asset ID")
    landmarks = add_item(parent, "Folder", lambda p: prop_str(p, "Name", "Cluckers Imported Landmarks"))

    def crest(p):
        prop_str(p, "Name", "Roost Crest")
        # Keep the mesh foot on the 2.60-stud fountain cap. Center and/or pose
        # independently of the scripted water jets and physical stone basin.
        scale = 1.32
        prop_cframe(p, "CFrame", -62, 2.60 + initial[1] * scale / 2, -103)
        prop_vector(p, "size", *(axis * scale for axis in initial))
        prop_vector(p, "InitialSize", *initial)
        ET.SubElement(ET.SubElement(p, "Content", {"name": "MeshContent"}), "uri").text = "rbxassetid://" + mesh_id
        prop_bool(p, "Anchored", True)
        for property_name in ("CanCollide", "CanTouch", "CanQuery"):
            prop_bool(p, property_name, False)
        prop_token(p, "Material", "1088")  # Metal
        prop_color(p, "Color3uint8", 174 / 255, 122 / 255, 64 / 255)
        prop_float(p, "Reflectance", .09)

    add_item(landmarks, "MeshPart", crest)

    roof_asset = assets["barnRoof"]
    roof_id, roof_size = roof_asset["meshAssetId"], roof_asset["initialSize"]
    if not roof_id.isascii() or not roof_id.isdecimal():
        raise ValueError("Barn roof requires a valid Roblox mesh asset ID")

    def standing_seam_roof(name, center, size, tint, reflectance, rotation=None):
        def mesh(p):
            prop_str(p, "Name", name)
            if rotation is None:
                prop_cframe(p, "CFrame", *center)
            else:
                prop_cframe(p, "CFrame", *center, rotation)
            prop_vector(p, "size", *size)
            prop_vector(p, "InitialSize", *roof_size)
            ET.SubElement(ET.SubElement(p, "Content", {"name": "MeshContent"}), "uri").text = "rbxassetid://" + roof_id
            prop_bool(p, "Anchored", True)
            for property_name in ("CanCollide", "CanTouch", "CanQuery", "DoubleSided"):
                prop_bool(p, property_name, False)
            prop_token(p, "Material", "1088")  # Metal
            prop_color(p, "Color3uint8", *(axis / 255 for axis in tint))
            prop_float(p, "Reflectance", reflectance)

        add_item(landmarks, "MeshPart", mesh)

    # Align the barn eaves just below the top of the eight-stud wall.
    standing_seam_roof("Cluckers Barn Roof", (38, 7.64 + roof_size[1] / 2, -102),
                       roof_size, (82, 75, 71), .07)
    # Turn the same ridge to run across the cottages.
    cottage_yaw = (0, 0, 1, 0, 1, 0, -1, 0, 0)
    cottage_roofs = ((-48, -48, (80, 66, 62)), (-48, 48, (94, 77, 59)),
                     (48, -48, (67, 82, 74)), (48, 48, (67, 78, 96)))
    for number, (x, z, tint) in enumerate(cottage_roofs, start=1):
        standing_seam_roof(f"Cottage Roof {number}", (x, 9.12, z), (14.55, 4.96, 17.40),
                           tint, .035, cottage_yaw)

    # Shallow roof with eaves just below the storefront cap and above the sign.
    # This replaces the decorative slab, not the building's wall or lit canopy.
    standing_seam_roof("KFS Standing-seam Roof", (-29, 7.55, 48), (15.40, 1.30, 24.40),
                       (137, 42, 35), .055)

    # The workshop's long ridge runs parallel to its three service bays.
    # Keep the eaves on the brick shell and above the sign and separate canopy.
    standing_seam_roof("Roost Motor Works Standing-seam Roof", (37.7, 7.88, 5),
                       (12.35, 1.80, 28.35), (52, 61, 63), .045)

    # Copper panels echo the bank trim without extending over the teller lane.
    standing_seam_roof("Roost Savings Copper Roof", (-35.5, 9.375, 16),
                       (17.15, 1.95, 21.20), (151, 91, 56), .075)


def cluckers_vehicle_art(root):
    asset = json.loads(Path(__file__).with_name("assets.json").read_text(encoding="utf-8"))["rallyShell"]
    mesh_id, initial = asset["meshAssetId"], asset["initialSize"]
    if not mesh_id.isascii() or not mesh_id.isdecimal():
        raise ValueError("Rally Shell requires a valid Roblox mesh asset ID")
    storage = add_item(root, "ServerStorage", lambda p: prop_str(p, "Name", "ServerStorage"))
    art = add_item(storage, "Folder", lambda p: prop_str(p, "Name", "Cluckers Vehicle Art"))

    def shell(p):
        prop_str(p, "Name", "Rally body")
        prop_cframe(p, "CFrame", 0, 0, 0)
        prop_vector(p, "size", 4.66, 1.03, 7.50)
        prop_vector(p, "InitialSize", *initial)
        ET.SubElement(ET.SubElement(p, "Content", {"name": "MeshContent"}), "uri").text = "rbxassetid://" + mesh_id
        prop_bool(p, "Anchored", True)
        for property_name in ("CanCollide", "CanTouch", "CanQuery", "DoubleSided"):
            prop_bool(p, property_name, False)
        prop_token(p, "Material", "1088")  # Metal
        prop_float(p, "Reflectance", .05)
        prop_color(p, "Color3uint8", 1, 1, 1)

    add_item(art, "MeshPart", shell)


def build(name, out_path):
    root = ET.Element("roblox", {
        "xmlns:xmime": "http://www.w3.org/2005/05/xmlmime",
        "xmlns:xsi": "http://www.w3.org/2001/XMLSchema-instance",
        "xsi:noNamespaceSchemaLocation": "http://www.roblox.com/roblox.xsd",
        "version": "4",
    })
    ET.SubElement(root, "External").text = "null"
    ET.SubElement(root, "External").text = "nil"

    ws = add_item(root, "Workspace", lambda p: prop_str(p, "Name", "Workspace"))
    part(ws, "Baseplate", 0, -1, 0, 120, 2, 120, (0.25, 0.3, 0.35))
    part(ws, "ArenaWallN", 0, 8, -60, 120, 16, 2, (0.2, 0.5, 0.8))
    part(ws, "ArenaWallS", 0, 8, 60, 120, 16, 2, (0.2, 0.5, 0.8))

    def spawn_props(p):
        prop_str(p, "Name", "SpawnLocation")
        prop_cframe(p, "CFrame", 0, 1, 0)
        prop_vector(p, "size", 12, 1, 12)
        prop_bool(p, "Anchored", True)
        prop_bool(p, "Neutral", True)
    add_item(ws, "SpawnLocation", spawn_props)

    lighting = add_item(root, "Lighting", lambda p: prop_str(p, "Name", "Lighting"))

    sss = add_item(root, "ServerScriptService",
                   lambda p: prop_str(p, "Name", "ServerScriptService"))
    if name == "Grand Theft Cluckers":
        cluckers_landmarks(ws)
        cluckers_vehicle_art(root)
        source = Path(__file__).with_name("cluckers.server.lua").read_text(encoding="utf-8")
        script(sss, "Cluckers", source)
    else:
        script(sss, "CoinGame", SERVER_SRC, "Script")

    sp = add_item(root, "StarterPlayer", lambda p: prop_str(p, "Name", "StarterPlayer"))
    sps = add_item(sp, "StarterPlayerScripts",
                   lambda p: prop_str(p, "Name", "StarterPlayerScripts"))
    if name == "Grand Theft Cluckers":
        source = Path(__file__).with_name("cluckers.client.lua").read_text(encoding="utf-8")
        script(sps, "CluckersDrive", source, "LocalScript")
    else:
        script(sps, "Superpowers", CLIENT_SRC, "LocalScript")

    xml = ET.tostring(root, encoding="utf-8")
    pretty = minidom.parseString(xml).toprettyxml(indent="  ", encoding="utf-8")
    # Roblox rejects an XML declaration: the file must start at <roblox>
    if pretty.startswith(b"<?xml"):
        pretty = pretty.split(b"?>", 1)[1].lstrip()
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(pretty)
    return out_path


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="Super Dash Arena")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    path = build(a.name, a.out)
    size = os.path.getsize(path)
    with open(path, encoding="utf-8") as f:
        txt = f.read()
    items = txt.count("<Item ")
    print(f"{a.name}: {path} ({size} bytes, {items} instances)")
