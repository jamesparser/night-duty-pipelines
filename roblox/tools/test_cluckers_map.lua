-- Headless integration check for the boot-time map and spawned HUD.
-- Uses actual Roblox datatypes and a minimal object/event adapter, not a Studio playtest.
local fs = require('@lune/fs')
local roblox = require('@lune/roblox')
local luau = require('@lune/luau')
local args = require('@lune/process').args
local model = roblox.deserializePlace(fs.readFile(assert(args[1], 'provide packaged place')))
local function signal()
    local callbacks = {}
    return {Connect = function(_,fn) table.insert(callbacks,fn) end,
        emit = function(_,...) for _, fn in callbacks do fn(...) end end}
end
local methods, mt = {}, {}
function mt.__index(self,key)
    if key == 'Position' then return self.CFrame and self.CFrame.Position end
    if key == 'CFrame' and self.ClassName == 'Attachment' then
        return roblox.CFrame.new(rawget(self,'Position') or roblox.Vector3.zero)
    end
    if key == 'Triggered' or key == 'ChildAdded' or key == 'OnServerEvent' then
        local s = signal()
        rawset(self,key,s)
        return s
    end
    return methods[key] or methods.FindFirstChild(self,key)
end
function mt.__newindex(self,key,value)
    rawset(self,key,value)
    if key == 'Parent' and value then table.insert(value._children,self) end
end
function methods:GetChildren() return self._children end
function methods:FindFirstChild(name)
    for _, x in self._children do if x.Name == name then return x end end
end
function methods:WaitForChild(name) return assert(self:FindFirstChild(name),name) end
function methods:FindFirstChildOfClass(class)
    for _, x in self._children do if x.ClassName == class then return x end end
end
methods.FindFirstChildWhichIsA = methods.FindFirstChildOfClass
function methods:IsA(class) return self.ClassName == class end
function methods:SetAttribute(k,v) self._attrs[k]=v end
function methods:GetAttribute(k) return self._attrs[k] end
local function new(class,parent)
    local x = setmetatable({_children={},_attrs={},ClassName=class,Name=class},mt)
    x.Parent = parent
    return x
end
local function named(class,parent,name)
    local x = new(class,parent)
    x.Name = name
    return x
end
local players, run, workspace = new('Players'),new('RunService'),new('Workspace')
players.PlayerAdded, players.PlayerRemoving = signal(),signal()
function players:GetPlayers() return {} end
run.Heartbeat, run.RenderStepped = signal(),signal()
local spawn = new('SpawnLocation',workspace)
local replicated = new('ReplicatedStorage')
local input = {TouchEnabled=false}
local services = {Players=players,RunService=run,ReplicatedStorage=replicated,Lighting=new('Lighting'),
    ContextActionService={},UserInputService=input}
local env = {Instance={new=new},game={GetService=function(_,n) return assert(services[n],n) end},workspace=workspace,
    require=function() return {GetControls=function() return {} end} end}
for _, k in {'Vector3','Vector2','CFrame','UDim','UDim2','Color3','Enum'} do env[k] = roblox[k] end
local function eval(src, name)
    luau.load(src,{debugName=name,environment=env,injectGlobals=true})()
end
eval(model.ServerScriptService.Cluckers.Source,'server')
assert(spawn.Transparency == 1 and spawn.CanCollide == false)
local pins = assert(replicated.CluckersMap)
local counts = {}
for _, pin in pins:GetChildren() do
    local kind = assert(pin:GetAttribute('Kind'))
    counts[kind] = (counts[kind] or 0)+1
    if kind == 'Road' then
        assert(pin:GetAttribute('Footprint').X > 0)
        local scene = assert(workspace['Cluckers Town'][pin.Name])
        assert(scene.Position == pin.Value and scene.Size == pin:GetAttribute('Footprint'))
    end
end
assert(#pins:GetChildren()==10 and counts.Road==3 and counts.Home==4 and counts.KFS==1 and counts.Garage==1 and counts.Car==1)
assert(pins['KFS Sell Bay'].Value.Z == 48)
assert(workspace['Cluckers Town']['KFS Roost'].Material == roblox.Enum.Material.Brick)
local plr = new('Player')
players.LocalPlayer = plr
local gui = new('PlayerGui',plr)
local scripts = new('PlayerScripts',plr)
new('PlayerModule',scripts)
local stats = named('Folder',plr,'leaderstats')
named('IntValue',stats,'Cash').Value = 50
named('IntValue',stats,'Drumsticks').Value = 3
plr.Character = new('Model')
local root = named('Part',plr.Character,'HumanoidRootPart')
root.CFrame = roblox.CFrame.lookAt(roblox.Vector3.new(0,3,48),roblox.Vector3.new(1,3,48))
local source = model.StarterPlayer.StarterPlayerScripts.CluckersDrive.Source
eval(source,'client desktop')
run.RenderStepped:emit(.1)
local hud = assert(gui.CluckersHud)
local map = assert(hud.TownMap)
for _, pin in pins:GetChildren() do assert(map[pin.Name],pin.Name) end
assert(map.AnchorPoint.Y == 1)
assert(hud.Wallet.Text == '$50  |  3 drumsticks')
assert(map.Heading.Visible and math.abs(map.Heading.Position.Y.Scale-.7) < .001)
assert(math.abs(map.Heading.Rotation-90) < .01)
plr.Character = nil
run.RenderStepped:emit(.1)
assert(not map.Heading.Visible)
input.TouchEnabled = true
local mobileGui = new('PlayerGui')
players.LocalPlayer = setmetatable({_children={mobileGui,scripts},_attrs={}},mt)
eval(source,'client touch')
assert(mobileGui.CluckersHud.TownMap.AnchorPoint.Y == 0)
print('map smoke passed: three roads, seven landmarks, cash HUD, heading, respawn, and touch placement')
