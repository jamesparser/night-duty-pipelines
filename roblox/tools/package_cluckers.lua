-- Preserve the full Roblox DataModel; replace only content owned by this build.
local fs = require('@lune/fs')
local roblox = require('@lune/roblox')
local compile = require('@lune/luau').compile
local args = require('@lune/process').args
local basePath, xmlPath, outputPath = args[1],args[2],args[3]
assert(basePath and xmlPath and outputPath, 'usage: lune run tools/package_cluckers.lua baseplate.bin place.rbxlx release.rbxl')
local base = roblox.deserializePlace(fs.readFile(basePath))
local authored = roblox.deserializePlace(fs.readFile(xmlPath))
local ws = assert(base:FindFirstChildOfClass('Workspace'))
local authoredWs = assert(authored:FindFirstChildOfClass('Workspace'))
assert(ws:FindFirstChildOfClass('Terrain'),'baseplate lacks Terrain')
for _, name in {'Baseplate','ArenaWallN','ArenaWallS','SpawnLocation','Cluckers Imported Landmarks'} do
    local old = ws:FindFirstChild(name)
    if old then old:Destroy() end
end
local spawn = assert(authoredWs:FindFirstChildOfClass('SpawnLocation'))
spawn:Clone().Parent = ws
local landmarks = assert(authoredWs:FindFirstChild('Cluckers Imported Landmarks'))
landmarks:Clone().Parent = ws
local vehicleArt = assert(authored:GetService('ServerStorage'):FindFirstChild('Cluckers Vehicle Art'))
local storage = base:GetService('ServerStorage')
local oldArt = storage:FindFirstChild(vehicleArt.Name)
if oldArt then oldArt:Destroy() end
vehicleArt:Clone().Parent = storage
local function install(target, script)
    local prior = target:FindFirstChild(script.Name)
    if prior then prior:Destroy() end
    assert(#compile(script.Source) > 0)
    script:Clone().Parent = target
end
local server = assert(authored:FindFirstChildOfClass('ServerScriptService'):FindFirstChild('Cluckers'))
install(base:GetService('ServerScriptService'),server)
local client = assert(authored:FindFirstChildOfClass('StarterPlayer'):FindFirstChildOfClass('StarterPlayerScripts'):FindFirstChild('CluckersDrive'))
local basePlayer = base:GetService('StarterPlayer')
local scripts = basePlayer:FindFirstChildOfClass('StarterPlayerScripts')
if not scripts then
    scripts = roblox.Instance.new('StarterPlayerScripts')
    scripts.Parent = basePlayer
end
install(scripts,client)
local function validate(binary)
    local model = roblox.deserializePlace(binary)
    local count = #model:GetChildren()
    assert(count >= 40,'incomplete service tree')
    assert(model.Workspace:FindFirstChildOfClass('Terrain'),'missing terrain')
    assert(model.Workspace:FindFirstChildOfClass('SpawnLocation'),'missing spawn')
    local imported = assert(model.Workspace:FindFirstChild(landmarks.Name),'missing imported landmarks')
    local expected = {'Roost Crest','Cluckers Barn Roof','KFS Standing-seam Roof',
        'Roost Motor Works Standing-seam Roof','Roost Savings Copper Roof'}
    for i=1,4 do table.insert(expected,'Cottage Roof '..i) end
    for _, name in expected do
        local authoredPart = assert(landmarks:FindFirstChild(name),'missing authored mesh: '..name)
        local item = assert(imported:FindFirstChild(name),'missing imported mesh: '..name)
        assert(item:IsA('MeshPart') and item.MeshContent == authoredPart.MeshContent,'mesh URI changed: '..name)
        assert(item.Anchored and not item.CanCollide and not item.CanTouch and not item.CanQuery,'non-visual item: '..name)
        assert(item.CFrame == authoredPart.CFrame and item.Size == authoredPart.Size,'mesh transform changed: '..name)
    end
    local shell = assert(model:GetService('ServerStorage'):FindFirstChild(vehicleArt.Name):FindFirstChildOfClass('MeshPart'),'missing rally shell')
    assert(shell.MeshContent == vehicleArt:FindFirstChildOfClass('MeshPart').MeshContent,'rally mesh URI changed in binary')
    assert(shell.Anchored and not shell.CanCollide and not shell.CanTouch and not shell.CanQuery,'rally mesh must be visual only')
    assert(model.ServerScriptService.Cluckers.Source == server.Source,'server script mismatch')
    assert(model.StarterPlayer.StarterPlayerScripts.CluckersDrive.Source == client.Source,'client script mismatch')
    print(string.format('verified %d services, Terrain, spawn and both Luau sources (%d bytes)',count,#binary))
end
local binary = roblox.serializePlace(base)
validate(binary)
fs.writeFile(outputPath,binary)
