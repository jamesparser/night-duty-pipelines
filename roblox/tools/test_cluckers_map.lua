-- Headless integration check for the boot-time map and spawned HUD.
-- Uses actual Roblox datatypes and a minimal object/event adapter, not a Studio playtest.
local fs = require('@lune/fs')
local roblox = require('@lune/roblox')
local luau = require('@lune/luau')
local args = require('@lune/process').args
local model = roblox.deserializePlace(fs.readFile(assert(args[1], 'provide packaged place')))
assert(#model:GetChildren()>=40 and model.Workspace:FindFirstChildOfClass('Terrain'))
assert(model.Workspace:FindFirstChildOfClass('SpawnLocation'))
assert(#luau.compile(model.ServerScriptService.Cluckers.Source)>0)
assert(#luau.compile(model.StarterPlayer.StarterPlayerScripts.CluckersDrive.Source)>0)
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
    if key == 'Triggered' or key == 'ChildAdded' or key == 'OnServerEvent' or key == 'OnClientEvent'
        or (key == 'Activated' and self.ClassName == 'TextButton')
        or (key == 'CharacterAdded' and self.ClassName == 'Player') then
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
function methods:GetPropertyChangedSignal(key)
    local field = '_changed_'..key
    if not rawget(self,field) then self[field] = signal() end
    return self[field]
end
function methods:Sit(humanoid)
    self.Occupant, humanoid.SeatPart = humanoid,self
    self:GetPropertyChangedSignal('Occupant'):emit()
end
function methods:GetPivot() return self.PrimaryPart.CFrame end
function methods:PivotTo(next)
    local prior = self:GetPivot()
    for _, child in self._children do
        if child.CFrame then child.CFrame = next*prior:ToObjectSpace(child.CFrame) end
    end
end
function methods:Destroy()
    local parent = self.Parent
    if parent then table.remove(parent._children,assert(table.find(parent._children,self))) end
    rawset(self,'Parent',nil)
end
local saleReceipts = {}
function methods:FireClient(player,count,paid)
    assert(self.ClassName=='RemoteEvent' and self.Name=='CluckersSaleReceipt')
    assert(player.leaderstats.Drumsticks.Value==0 and player:GetAttribute('Cluckers_FirstDelivery'))
    table.insert(saleReceipts,{player,count,paid,player.leaderstats.Cash.Value})
end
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
local terrain, fills, hills = new('Terrain',workspace),{},{}
function terrain:FillBlock(cf,size,material)
    table.insert(fills,{cf.Position,size,material})
end
function terrain:FillBall(center,radius,material)
    table.insert(hills,{center,radius,material})
end
local replicated = new('ReplicatedStorage')
local input = {TouchEnabled=false}
local debrisQueue = {}
local debris = {AddItem=function(_, instance, lifetime) table.insert(debrisQueue,{instance,lifetime}) end}
local closest, rayHit, rayCount
rayCount = 0
function workspace:GetPartBoundsInBox(_,_,params)
    return closest and table.find(params.FilterDescendantsInstances,closest) and {closest} or {}
end
function workspace:Raycast()
    rayCount += 1
    if rayHit then return {Instance=rayHit,Position=rayHit.Position} end
end
local function noop() end
local importedRally = assert(model:GetService('ServerStorage'):FindFirstChild('Cluckers Vehicle Art'))
local packagedShell = assert(importedRally:FindFirstChild('Rally body'))
assert(packagedShell:IsA('MeshPart') and tostring(packagedShell.MeshContent):find('rbxassetid://115315488114774',1,true))
assert(packagedShell.Anchored and not packagedShell.CanCollide and not packagedShell.CanTouch and not packagedShell.CanQuery)
assert(packagedShell.Material==roblox.Enum.Material.Metal)
local storage = new('ServerStorage')
local mockShell = named('MeshPart',named('Folder',storage,importedRally.Name),packagedShell.Name)
local shellProperties = {'Name','Size','Anchored','CanCollide','CanTouch','CanQuery','Material','MeshContent'}
for _, prop in shellProperties do mockShell[prop] = packagedShell[prop] end
function mockShell:Clone()
    local shell = new('MeshPart')
    for _, prop in shellProperties do shell[prop] = self[prop] end
    return shell
end
local services = {Players=players,RunService=run,ReplicatedStorage=replicated,ServerStorage=storage,Lighting=new('Lighting'),
    ContextActionService={BindAction=function(self,name,fn,_,...) self[name]={fn,...} end,
        SetTitle=noop,SetPosition=noop,UnbindAction=noop},GuiService={},UserInputService=input,Debris=debris}
local delayed = {}
local fixedClock
local env = {Instance={new=new},game={GetService=function(_,n) return assert(services[n],n) end},workspace=workspace,
    os={clock=function() return fixedClock or os.clock() end},
    RaycastParams={new=function() return {} end},OverlapParams={new=function() return {} end},task={delay=function(s,fn)
        if s==9 then table.insert(delayed,fn) end
    end},
    require=function() return {GetControls=function()
        return {GetMoveVector=function() return input.MoveVector or roblox.Vector3.zero end}
    end} end}
-- CFrame.lookAt is used by the gameplay tracer. The Roblox ray itself is stubbed above.
local hostTypeof = typeof
env.typeof = function(v) return hostTypeof(v) end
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
assert(#pins:GetChildren()==17 and counts.Road==6 and counts.Water==1 and counts.Home==4 and counts.KFS==1 and counts.Garage==1 and counts.Car==1 and counts.Farm==1 and counts.Plaza==1 and counts.Bank==1)
assert(pins['KFS Sell Bay'].Value.Z == 48)
local town = assert(workspace['Cluckers Town'])
local sky = assert(services.Lighting['Roost Late Afternoon'])
assert(sky.ClassName=='Atmosphere' and sky.Density>0 and sky.Density<.3 and sky.Haze>0)
local sideHills = {east=0, west=0, north=0, south=0}
assert(#hills==16)
for _, hill in hills do
    local center,radius,material = table.unpack(hill)
    assert(center.Y<0 and center.Y+radius>0 and material==roblox.Enum.Material.Grass)
    -- Includes clearance for Roblox's four-stud terrain voxels.
    local side = center.X-radius>=124 and 'east' or center.X+radius<=-124 and 'west'
        or center.Z-radius>=124 and 'south' or center.Z+radius<=-124 and 'north'
    assert(side,'hill can clip the playable meadow')
    sideHills[side] += 1
end
for _, count in sideHills do assert(count==4,'missing horizon on a side of town') end
print('horizon passed: atmosphere, sixteen rounded grass hills, and terrain clearance on all four sides')
local sellBay, delivery = assert(town['KFS Sell Bay']),assert(town['KFS Delivery Lane'])
assert(not sellBay.CanCollide and not sellBay.CanTouch and not sellBay.CanQuery)
assert(sellBay.Material==roblox.Enum.Material.Asphalt and sellBay.Position==pins['KFS Sell Bay'].Value)
assert(sellBay.ProximityPrompt.ActionText=='Sell drumsticks' and sellBay.ProximityPrompt.MaxActivationDistance==12)
local laneDetails, approach = {},{}
for _, p in delivery:GetChildren() do
    assert(p.Anchored and not p.CanCollide and not p.CanTouch and not p.CanQuery)
    laneDetails[p.Name] = (laneDetails[p.Name] or 0)+1
    if p.Name=='Approach Chevron' then
        local side = p.Position.Z > sellBay.Position.Z and 1 or -1
        approach[side] = (approach[side] or 0)+1
        assert(math.abs(p.Position.Z-sellBay.Position.Z)-p.Size.Z/2 > sellBay.Size.Z/2)
        assert(math.abs(p.Position.X) < 8)
    elseif p.Name=='Lane Marker' then
        assert(math.abs(p.Position.X)-p.Size.X/2 > 8,'marker extends into the sale zone')
    elseif p.Name=='Canopy Lamp' then
        assert(p.PointLight.Brightness>0 and p.PointLight.Range==11)
    end
end
assert(laneDetails['Cream Lane Edge']==2 and laneDetails['Lane Marker']==4 and laneDetails['Lane Reflector']==4)
assert(approach[-1]==2 and approach[1]==2 and laneDetails['Canopy Lamp']==2)
print('KFS lane passed: both approaches marked, four reflectors, lit canopy, sale prompt and map pin unchanged')
local canal = assert(town['Canal Crossing'])
local water, deck = assert(canal['Roost Canal']),assert(canal['Bridge Deck'])
local crossing, bypass = town['Canal Crossing Road'],town['East Bypass']
assert(#fills==2 and fills[1][3]==roblox.Enum.Material.Sand and fills[2][3]==roblox.Enum.Material.Water)
assert(fills[1][1].Y+fills[1][2].Y/2 == fills[2][1].Y-fills[2][2].Y/2)
assert(fills[2][1]==water.Position and fills[2][2].X==20 and fills[2][2].Z==128)
assert(water.Transparency==1 and water.CanCollide==false and pins['Roost Canal'].Value==water.Position)
assert(deck.CanCollide~=false and deck.Size.X>water.Size.X and deck.Position.Y+deck.Size.Y/2>=.04)
assert(crossing.Position.X+crossing.Size.X/2 > bypass.Position.X-bypass.Size.X/2,'crossing misses bypass')
local rails, lights, shore = 0,0,0
for _, part in canal:GetChildren() do
    if part.Name:match('Rail$') then
        rails += 1
        assert(part.CanCollide~=false and part.Material==roblox.Enum.Material.Metal)
        if part.Name=='Canal Bank Rail' then
            assert(math.abs(part.Position.Z)-part.Size.Z/2>=5, 'rail blocks crossing approach')
        end
    elseif part.Name=='Bridge Lantern' then
        lights += 1
        assert(part.PointLight.Brightness>0 and part.CanQuery==false)
    end
end
for _, p in town:GetChildren() do
    if p.Name=='Meadow' then
        shore += 1
        assert(math.abs(p.Position.X-water.Position.X)>=(p.Size.X+water.Size.X)/2
            or math.abs(p.Position.Z-water.Position.Z)>=(p.Size.Z+water.Size.Z)/2,'meadow covers water')
    end
end
assert(rails==10 and lights==4 and shore==4)
local promenade = assert(canal['Roost Canal Promenade'])
local walks, lamps, strips = 0,0,0
local steps = {[-1]={},[1]={}}
local gates = {[-1]={},[1]={}}
for _, p in canal:GetChildren() do
    if p.Name=='Canal End Rail' then
        local inner = math.abs(p.Position.X-water.Position.X)-p.Size.X/2
        assert(inner>2.19 and inner<2.21)
        local side = math.sign(p.Position.Z)
        gates[side][math.sign(p.Position.X-water.Position.X)] = inner
    end
end
for _, p in promenade:GetChildren() do
    if p.Name=='Canal Exit Step' then
        assert(p.CanCollide~=false and not p.CanTouch and p.Size.X==4)
        assert(p.Position.X==water.Position.X and p.Material==roblox.Enum.Material.Concrete)
        table.insert(steps[math.sign(p.Position.Z)],p)
    else
        assert(not p.CanCollide and not p.CanTouch and not p.CanQuery,p.Name)
        if p.Name=='Waterside Walk' then
            walks += 1
            assert(math.abs(p.Position.Z)-p.Size.Z/2 >= 5.5)
            assert(math.abs(p.Position.X-water.Position.X)-p.Size.X/2 > water.Size.X/2)
        elseif p.Name=='Path Bollard' then
            lamps += 1
            assert(p.PointLight.Range==7 and p.PointLight.Brightness>0)
        elseif p.Name=='Step Safety Strip' then
            strips += 1
        end
    end
end
assert(walks==4 and lamps==12 and strips==20)
for direction, bank in steps do
    assert(#bank==10 and gates[direction][-1] and gates[direction][1])
    table.sort(bank,function(a,b) return math.abs(a.Position.Z)<math.abs(b.Position.Z) end)
    local prior = -8
    for i, tread in bank do
        local top = tread.Position.Y+tread.Size.Y/2
        assert(math.abs(top-prior-.8)<.001,'stairs are not evenly stepped')
        if i>1 then assert(math.abs(tread.Position.Z-bank[i-1].Position.Z)<tread.Size.Z) end
        prior = top
    end
    assert(math.abs(prior)<.001 and math.abs(bank[10].Position.Z)+bank[10].Size.Z/2>64,'stairs do not reach meadow')
end
print('canal integration passed: two terrain layers, solid bridge, bypass link, four lit walks and two 10-step pedestrian exits')
do
    local guides = assert(canal:FindFirstChild('Bridge Wayfinding'),'missing directional canal approach signs')
    assert(not canal:FindFirstChild('Canal Signpost'),'legacy floating bridge label remains')
    local plaques, posts, seen = 0,0,{}
    for _, item in guides:GetChildren() do
        local px, pz = item.Position.X,item.Position.Z
        local west = px < deck.Position.X
        assert(item.Anchored and not item.CanCollide and not item.CanTouch and not item.CanQuery)
        assert(math.abs(pz)-item.Size.Z/2 > crossing.Size.Z/2,'canal sign overhangs the crossing lane')
        assert(item.Position.Y-item.Size.Y/2>=0, 'canal sign drops below grass')
        assert((west and pz>0) or (not west and pz<0),'sign does not sit on right shoulder along approach')
        if west then
            assert(px-item.Size.X/2 > crossing.Position.X-crossing.Size.X/2)
            assert(px+item.Size.X/2 < water.Position.X-13.15-4.7/2)
        else
            assert(px-item.Size.X/2 > water.Position.X+13.15+4.7/2)
            assert(px+item.Size.X/2 < bypass.Position.X-bypass.Size.X/2)
        end
        if item.Name=='Canal Crossing Plaque' then
            local gui = assert(item.SurfaceGui)
            local destination = west and 'East Bypass' or 'Roost Motor Works'
            assert(gui.Face==(west and roblox.Enum.NormalId.Left or roblox.Enum.NormalId.Right))
            assert(gui['Crossing Name'].Text=='ROOST CANAL' and gui.Destination.Text==destination)
            assert(gui['Crossing Name'].TextScaled and gui.Destination.TextScaled and gui.MaxDistance==65)
            assert(not seen[destination],'duplicate direction on canal signage')
            seen[destination] = true
            plaques += 1
        elseif item.Name=='Bridge Sign Post' then
            posts += 1
        end
    end
    assert(posts==2 and plaques==2)
    print('Canal wayfinding passed: both approach faces, destination text, safe clearance and no collision or queries')
end
local plaza = assert(town['Roost Square'])
assert(pins['Roost Square'].Value == plaza['Roost Square'].Position)
local access, square, road = plaza['Plaza Access'],plaza['Roost Square'],town['Farm Road']
assert(access.Position.Z+access.Size.Z/2 >= road.Position.Z-road.Size.Z/2)
assert(access.Position.Z-access.Size.Z/2 <= square.Position.Z+square.Size.Z/2)
local towers, lanterns, glazing = 0,0,0
for _, p in plaza:GetChildren() do
    if p.Name == 'Tower Core' then
        towers += 1
        assert(p.Position.Z+p.Size.Z/2 < access.Position.Z-access.Size.Z/2)
        assert(p.CanCollide ~= false and p.CanQuery ~= false)
    elseif p.ClassName ~= 'Folder' then
        assert(not p.CanCollide and not p.CanQuery and not p.CanTouch, p.Name)
    end
    if p.Name == 'Glazed Ribbon' then glazing += 1; assert(p.Material == roblox.Enum.Material.Glass) end
    if p.Name == 'Plaza Lantern' then lanterns += 1; assert(p.PointLight.Brightness > 0) end
end
assert(towers==2 and lanterns==2 and glazing>=10)
local fountain = assert(plaza['Roost Square Fountain'])
local basin, pool, crown = fountain['Stone Basin'],fountain['Pool Surface'],fountain['Bronze Crown']
assert(basin.Anchored and basin.Shape==roblox.Enum.PartType.Cylinder and basin.CanCollide~=false)
assert(basin.CFrame.RightVector.Y>.99 and pool.Material==roblox.Enum.Material.Glass)
local radius = fountain['Limestone Rim'].Size.Z/2
assert(basin.Position.Z+radius<access.Position.Z-access.Size.Z/2,'fountain blocks front access')
for _, p in plaza:GetChildren() do
    if p.Name=='Tower Core' then
        assert(math.abs(p.Position.X-basin.Position.X)-p.Size.X/2-radius>=2,'fountain leaves no side path')
    end
end
for _, p in fountain:GetChildren() do
    assert(p.Anchored and p.Shape==roblox.Enum.PartType.Cylinder)
    if p~=basin then assert(not p.CanCollide and not p.CanTouch and not p.CanQuery,p.Name) end
end
local seenDirections, jets = {},0
for _, jet in crown:GetChildren() do
    if jet.ClassName=='Beam' then
        assert(jet.Attachment0.Parent==crown and jet.Attachment1.Parent==pool and jet.FaceCamera)
        local start, finish = crown.CFrame*jet.Attachment0.CFrame,pool.CFrame*jet.Attachment1.CFrame
        local delta = finish.Position-pool.Position
        local horizontal = roblox.Vector3.new(delta.X,0,delta.Z)
        assert(horizontal.Magnitude<pool.Size.Z/2 and finish.Position.Y<start.Position.Y)
        assert(start.RightVector.Y>0 and finish.RightVector.Y<0 and finish.RightVector:Dot(horizontal)>0)
        local direction = string.format('%.0f,%.0f',math.round(horizontal.Unit.X),math.round(horizontal.Unit.Z))
        assert(not seenDirections[direction],'two jets point in the same direction')
        seenDirections[direction],jets = true,jets+1
    end
end
assert(jets==4,'missing fountain jets')
local imported = assert(model.Workspace:FindFirstChild('Cluckers Imported Landmarks'))
local crest = assert(imported:FindFirstChild('Roost Crest'))
assert(crest:IsA('MeshPart'))
assert(tostring(crest.MeshContent):find('rbxassetid://83027176183687',1,true),'wrong mesh content')
assert(crest.Anchored and not crest.CanCollide and not crest.CanQuery and not crest.CanTouch)
assert(crest.Material==roblox.Enum.Material.Metal and crest.Color.R>crest.Color.G and crest.Color.G>crest.Color.B)
local footHeight = crest.CFrame.Y-crest.Size.Y/2
assert(math.abs(footHeight - (crown.Position.Y+crown.Size.X/2))<.001,'sculpture does not rest on its crown')
assert(math.abs(crest.CFrame.X-basin.Position.X)+crest.Size.X/2<radius)
assert(math.abs(crest.CFrame.Z-basin.Position.Z)+crest.Size.Z/2<radius)
print('Roost Square passed: tower facades, lights, fountain jets, imported bronze crest and clear pedestrian paths')
for _, name in {'West Bypass','East Bypass'} do
    local side = assert(town[name])
    assert(side.Material == roblox.Enum.Material.Asphalt and side.CanCollide == false and side.CanQuery == false)
    assert(math.abs(side.Position.X)+side.Size.X/2<113, 'bypass extends into the vehicle boundary')
    for _, crossName in {'Farm Road','Market Road'} do
        local cross = assert(town[crossName])
        assert(math.abs(cross.Position.Z-side.Position.Z)<=(cross.Size.Z+side.Size.Z)/2, 'side road has a gap')
        assert(math.abs(cross.Position.X-side.Position.X)+side.Size.X/2<=cross.Size.X/2, 'junction does not cover both lanes')
    end
end
do
    local store = assert(town['KFS Roost'])
    local roof = assert(imported:FindFirstChild('KFS Standing-seam Roof'))
    local canopy, sign = assert(town['Drive-through canopy']), assert(town['KFS Fascia'])
    assert(store.Material == roblox.Enum.Material.Brick and store.CanCollide ~= false and store.CanQuery ~= false)
    assert(not town:FindFirstChild('KFS Roof'),'legacy roof slab still obscures the mesh')
    assert(roof:IsA('MeshPart') and roof.MeshContent == imported['Cluckers Barn Roof'].MeshContent)
    assert(roof.Anchored and not roof.CanCollide and not roof.CanTouch and not roof.CanQuery)
    assert(roof.Material==roblox.Enum.Material.Metal and roof.Color==sign.Color)
    assert(roof.CFrame.RightVector.X>.99 and roof.CFrame.UpVector.Y>.99 and roof.CFrame.LookVector.Z<-.99)
    local center = roof.CFrame.Position
    assert(center.X==store.Position.X and center.Z==store.Position.Z)
    assert(roof.Size.X-store.Size.X>1 and roof.Size.Z-store.Size.Z>1,'roof leaves a bare storefront edge')
    local underside, wallTop = center.Y-roof.Size.Y/2, store.Position.Y+store.Size.Y/2
    assert(underside<wallTop and wallTop-underside<.18,'roof eaves do not meet the wall top')
    assert(underside>sign.Position.Y+sign.Size.Y/2+.025,'eave obscures the shop sign')
    assert(underside>canopy.Position.Y+canopy.Size.Y/2+1,'eave touches the canopy')
    assert(center.X+roof.Size.X/2<sellBay.Position.X-sellBay.Size.X/2,'roof hangs over the sale lane')
    assert(not canopy.CanCollide and not canopy.CanTouch and not canopy.CanQuery)
    print('KFS roof passed: original metal mesh, fitted eaves, clear signage and canopy, no collision or sale changes')
end
local workshop = assert(town['Roost Motor Works'])
assert(pins.Garage.Value == workshop.Garage.Position)
local main = town['Main Street']
local shoulder = main.Position.X + main.Size.X/2
local shell = workshop['Workshop Shell']
assert(shell.Material == roblox.Enum.Material.Brick and shell.CanCollide ~= false and shell.CanQuery ~= false)
local doors, lights = 0,0
for _, p in workshop:GetChildren() do
    assert(p.Position.X - p.Size.X/2 > shoulder, p.Name..' blocks Main Street')
    if p ~= shell then
        assert(p.CanQuery == false and p.CanCollide == false and p.CanTouch == false, p.Name)
    end
    if p.Name == 'Roll-up Door' then doors += 1 end
    if p.Name == 'Bay Light' then lights += 1; assert(p.PointLight.Enabled ~= false) end
end
assert(doors == 3 and lights == 3 and workshop['Workshop Sign'].SurfaceGui.TextLabel.Text == 'ROOST MOTOR WORKS')
do
    local art = assert(imported:FindFirstChild('Roost Motor Works Standing-seam Roof'), 'missing workshop roof mesh')
    local sign, canopy = workshop['Workshop Sign'], workshop['Drive-up Canopy']
    assert(not workshop:FindFirstChild('Standing-seam Roof'),'legacy workshop roof slab')
    assert(art:IsA('MeshPart') and art.MeshContent == imported['Cluckers Barn Roof'].MeshContent)
    assert(art.Material == roblox.Enum.Material.Metal and art.Color == roblox.Color3.fromRGB(52,61,63))
    assert(art.Anchored and not art.CanCollide and not art.CanTouch and not art.CanQuery)
    assert(art.CFrame.RightVector.X>.99 and art.CFrame.UpVector.Y>.99 and art.CFrame.LookVector.Z<-.99)
    local center, half = art.CFrame.Position, art.Size/2
    local eave, wallTop = center.Y-half.Y, shell.Position.Y+shell.Size.Y/2
    assert(center.X == shell.Position.X and center.Z == shell.Position.Z,'roof is not centered')
    assert(art.Size.X-shell.Size.X>1 and art.Size.Z-shell.Size.Z>1,'roof does not cover all eaves')
    assert(eave<wallTop and wallTop-eave<.18,'eave does not meet the shell')
    assert(eave>sign.Position.Y+sign.Size.Y/2+.02,'eave obscures the workshop sign')
    assert(eave>canopy.Position.Y+canopy.Size.Y/2+.6,'roof overlaps the canopy')
    local forecourtEdge = workshop.Garage.Position.X+workshop.Garage.Size.X/2
    assert(center.X-half.X>forecourtEdge-.85 and center.X-half.X>shoulder,'eaves extend past the edge of the forecourt')
    for _, name in {'Speed','Armor','Roof Plunger','Roost Teal','Sunset Copper','Orchard Plum'} do
        local station = assert(workshop:FindFirstChild(name))
        assert(center.X-half.X>station.Position.X+station.Size.X/2,'eave hangs over '..name)
    end
    print('Workshop roof passed: original graphite mesh, eave coverage, clear sign, canopy and three service bays')
end
local farm = assert(town['Cluckers Farm'])
assert(pins['Cluckers Farm'].Value == farm['Cluckers Farm'].Position)
assert(farm['Farm Entrance'].CanCollide == false and farm['Farm Entrance'].CanQuery == false)
assert(farm['Barn Walls'].Material == roblox.Enum.Material.WoodPlanks and farm.Silo.Shape == roblox.Enum.PartType.Cylinder)
local wall, driveway = farm['Barn Walls'],farm['Farm Entrance']
local roof = assert(imported:FindFirstChild('Cluckers Barn Roof'))
assert(roof:IsA('MeshPart') and roof.Anchored and roof.Material==roblox.Enum.Material.Metal)
assert(tostring(roof.MeshContent):find('rbxassetid://121669524270106',1,true))
assert(not roof.CanQuery and not roof.CanTouch and not roof.CanCollide)
-- The boot adapter leaves untouched Roblox BasePart defaults as nil.
assert(wall.CanCollide~=false and wall.CanQuery~=false and roof.CFrame.X==wall.Position.X and roof.CFrame.Z==wall.Position.Z)
local eaves, ridge = roof.CFrame.Y-roof.Size.Y/2,roof.CFrame.Y+roof.Size.Y/2
local wallTop = wall.Position.Y+wall.Size.Y/2
assert(eaves>wallTop-.5 and eaves<wallTop and ridge>wallTop+4.9 and ridge<wallTop+5.2)
assert(roof.Size.X>wall.Size.X and roof.Size.Z>wall.Size.Z)
assert(roof.CFrame.X+roof.Size.X/2<driveway.Position.X-driveway.Size.X/2,'roof crosses the farm drive')
local crossings, flock = 0,0
assert(not farm:FindFirstChild('Pitched Barn Roof'),'duplicate primitive roof')
print('Barn roof passed: imported standing seams, matching eaves, inert art and open farm entrance')
do
    local tints = {}
    for i=1,4 do
        local cottage = assert(town:FindFirstChild('House '..i))
        local art = assert(imported:FindFirstChild('Cottage Roof '..i))
        local floor = assert(cottage:FindFirstChild('Cottage Floor'))
        local porch = assert(cottage:FindFirstChild('Porch'))
        local lintel = assert(cottage:FindFirstChild('Door Lintel'))
        local front = assert(cottage:FindFirstChild('Front Wall'))
        local back = assert(cottage:FindFirstChild('Back Wall'))
        local side = assert(cottage:FindFirstChild('Side Wall'))
        assert(art:IsA('MeshPart') and art.MeshContent==roof.MeshContent and art.Material==roblox.Enum.Material.Metal)
        assert(art.Anchored and not art.CanCollide and not art.CanTouch and not art.CanQuery)
        assert(not cottage:FindFirstChild('Pitched Cottage Roof'),'duplicate primitive cottage roof')
        local frame = art.CFrame -- Lune reconstructs BasePart position from the serialized transform.
        assert(frame.X==floor.Position.X and frame.Z==floor.Position.Z,'roof not centered on plot '..i)
        assert(frame.RightVector==roblox.Vector3.new(0,0,-1) and frame.LookVector==roblox.Vector3.new(-1,0,0),'ridge is not parallel to the front wall')
        assert(art.Size.Z*.5>math.abs(side.Position.X-floor.Position.X)+side.Size.X*.5)
        assert(art.Size.X*.5>front.Position.Z-floor.Position.Z+front.Size.Z*.5)
        assert(art.Size.X*.5>floor.Position.Z-back.Position.Z+back.Size.Z*.5)
        assert(art.Size.X*.5<porch.Position.Z-floor.Position.Z,'roof extends beyond porch center')
        assert(frame.Y-art.Size.Y*.5>6.5 and frame.Y+art.Size.Y*.5>11.4)
        assert(lintel.CanCollide~=false and front.CanCollide~=false and side.CanCollide~=false)
        local openingHalfWidth = math.abs(front.Position.X-floor.Position.X)-front.Size.X*.5
        assert(openingHalfWidth>2 and lintel.Position.Y-lintel.Size.Y*.5>5)
        assert(not tints[tostring(art.Color)],'duplicate cottage roof color')
        tints[tostring(art.Color)] = true
    end
    print('Cottage roofs passed: four tints, aligned ridges and eaves, inert meshes, unchanged walk-in openings')
end
for _, child in town:GetChildren() do
    if child.Name == 'Crosswalk Stripe' then
        crossings += 1
        assert(child.CanQuery == false and child.CanCollide == false)
    elseif child.Name == 'Chicken' and child.Position.X > 50 and child.Position.Z < -89 then
        flock += 1
    end
end
assert(crossings == 22 and flock == 3)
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
do
    local drivingHint = assert(hud.DrivingHint)
    local originalText, originalColor = drivingHint.Text,drivingHint.TextColor3
    local event = assert(replicated.CluckersSaleReceipt)
    fixedClock = 50
    event.OnClientEvent:emit(1,10)
    assert(drivingHint.Text=='KFS sale: 1 drumstick  |  +$10' and drivingHint.TextColor3~=originalColor)
    fixedClock = 52.9
    run.RenderStepped:emit(.1)
    assert(drivingHint.Text=='KFS sale: 1 drumstick  |  +$10')
    event.OnClientEvent:emit(3,30)
    fixedClock = 53.1
    run.RenderStepped:emit(.1)
    assert(drivingHint.Text=='KFS sale: 3 drumsticks  |  +$30')
    fixedClock = 56
    run.RenderStepped:emit(.1)
    assert(drivingHint.Text==originalText and drivingHint.TextColor3==originalColor)
    fixedClock = nil
end
local map = assert(hud.TownMap)
for _, pin in pins:GetChildren() do assert(map[pin.Name],pin.Name) end
assert(map['Roost Square'].Text=='PLZ' and map['Roost Square'].ZIndex==3)
assert(map['Savings Drive-through'].Text=='$' and map['Savings Drive-through'].ZIndex==3)
assert(map['Roost Canal'].ZIndex < map['Canal Crossing Road'].ZIndex)
assert(map['Roost Canal'].BackgroundColor3 ~= map['Canal Crossing Road'].BackgroundColor3)
assert(map.AnchorPoint.Y == 1)
local guide, ring = assert(hud.FirstDelivery),assert(map.DeliveryWaypoint)
local wallet, savings = assert(hud.Wallet),assert(hud.Savings)
local compactGuide = guide.Position
assert(wallet.Text == '$50  |  3 drumsticks' and not savings.Visible)
plr:SetAttribute('Cluckers_Savings',25)
run.RenderStepped:emit(.1)
assert(wallet.Text == '$50  |  3 drumsticks' and savings.Visible and savings.Text == 'Saved: $25')
assert(wallet.Position.Y.Offset+wallet.Size.Y.Offset < savings.Position.Y.Offset)
assert(savings.Position.Y.Offset+savings.Size.Y.Offset < guide.Position.Y.Offset)
assert(wallet.Position.X == savings.Position.X and guide.Position.X == savings.Position.X)
plr:SetAttribute('Cluckers_Savings',0)
run.RenderStepped:emit(.1)
assert(not savings.Visible and savings.Text == '' and guide.Position == compactGuide)
plr:SetAttribute('Cluckers_Savings',5)
run.RenderStepped:emit(.1)
assert(savings.Visible and savings.Text == 'Saved: $5')
local statsIndex = assert(table.find(plr:GetChildren(),stats))
table.remove(plr:GetChildren(),statsIndex)
run.RenderStepped:emit(.1)
assert(not savings.Visible and savings.Text == '' and wallet.Text == '' and not guide.Visible)
plr:SetAttribute('Cluckers_Savings',0)
table.insert(plr:GetChildren(),statsIndex,stats)
run.RenderStepped:emit(.1)
assert(wallet.Text == '$50  |  3 drumsticks' and guide.Visible and guide.Position == compactGuide)
local beacon = assert(hud.FirstDeliveryBeacon)
local anchor, landmark = assert(beacon.Adornee),assert(beacon.Landmark)
assert(anchor.Parent==workspace and anchor.Anchored and anchor.Transparency==1)
assert(not anchor.CanCollide and not anchor.CanTouch and not anchor.CanQuery and not anchor.CastShadow)
assert(guide.Visible and ring.Visible and guide.Text=='First delivery: Sell at KFS\n0 studs away')
assert(ring.Position==map['KFS Sell Bay'].Position and not beacon.Enabled,'beacon crowds the KFS prompt')
stats.Drumsticks.Value = 0
run.RenderStepped:emit(.1)
assert(guide.Text:find('Get a car',1,true) and ring.Position==map['Car Pickup'].Position)
assert(beacon.Enabled and landmark.Text=='Get a car' and anchor.Position==pins['Car Pickup'].Value)
local passengerSeat = new('Seat')
passengerSeat.CFrame = root.CFrame
passengerSeat:SetAttribute('CluckersSeat','Gunner')
local clientHumanoid = new('Humanoid',plr.Character)
do
    local driveRemote = replicated.CluckersDrive
    local packets = {}
    function driveRemote:FireServer(throttle,turn)
        table.insert(packets,{throttle,turn})
    end
    local testSeat = new('Seat')
    testSeat.CFrame = root.CFrame
    testSeat:SetAttribute('CluckersSeat','Driver')
    clientHumanoid.SeatPart = testSeat
    for _, sample in {{.12,-.19,0,0},{.6,-.6,.5,.5},{-.6,.6,-.5,-.5},{1,-1,1,1},{0,0,0,0}} do
        input.MoveVector = roblox.Vector3.new(sample[1],0,sample[2])
        run.RenderStepped:emit(.1)
        local packet = packets[#packets]
        assert(packet and math.abs(packet[1]-sample[3])<1e-6 and math.abs(packet[2]-sample[4])<1e-6,
            'client lost proportional stick input or sent drift')
    end
    clientHumanoid.SeatPart = passengerSeat
    run.RenderStepped:emit(.1)
    assert(#packets==5,'gunner sent driver controls')
    clientHumanoid.SeatPart = nil
    input.MoveVector = nil
    -- Restore the tutorial state changed by the mock drive.
    plr.CharacterAdded:emit(plr.Character)
end
clientHumanoid.SeatPart = passengerSeat
run.RenderStepped:emit(.1)
assert(guide.Text:find('Find chickens',1,true) and ring.Position==map['Cluckers Farm'].Position)
assert(not beacon.Enabled and ring.Visible,'distant farm needs the minimap, not a world label')
clientHumanoid.SeatPart = nil
root.CFrame = roblox.CFrame.new(54,3,-53)
run.RenderStepped:emit(.1)
assert(guide.Text:find('Find chickens',1,true),'waypoint reset while picking up on foot')
assert(beacon.Enabled and landmark.Text=='Find chickens' and anchor.Position==pins['Cluckers Farm'].Value)
root.CFrame = roblox.CFrame.lookAt(roblox.Vector3.new(0,3,48),roblox.Vector3.new(1,3,48))
if source:find('player.CharacterAdded:Connect',1,true) then
    plr.CharacterAdded:emit(plr.Character)
    run.RenderStepped:emit(.1)
    assert(guide.Text:find('Get a car',1,true) and ring.Position==map['Car Pickup'].Position)
    print('first-delivery guide returns to the car pickup on respawn')
end
stats.Drumsticks.Value = 1
local atBay = root.CFrame
root.CFrame = roblox.CFrame.new(18,3,48)
run.RenderStepped:emit(.1)
assert(guide.Visible and ring.Position==map['KFS Sell Bay'].Position)
assert(beacon.Enabled and landmark.Text=='Sell at KFS' and anchor.Position==pins['KFS Sell Bay'].Value)
plr:SetAttribute('Cluckers_FirstDelivery',true)
run.RenderStepped:emit(.1)
assert(not guide.Visible and not ring.Visible and not beacon.Enabled)
do
    local button, menu = assert(hud.RouteMenuButton),assert(hud.RouteMenu)
    local controls = assert(services.ContextActionService.CluckersTownRoutes)
    local guiService = services.GuiService
    local key, result = roblox.Enum.KeyCode,roblox.Enum.ContextActionResult
    local begin = roblox.Enum.UserInputState.Begin
    assert(controls[2]==key.M and controls[3]==key.ButtonY)
    plr:SetAttribute('Cluckers_FirstDelivery',false)
    run.RenderStepped:emit(.1)
    assert(not button.Visible and not menu.Visible)
    assert(controls[1](nil,begin,{KeyCode=key.M})==result.Pass)
    button.Activated:emit()
    menu.Route3.Activated:emit()
    assert(not menu.Visible and guide.Text:find('First delivery:',1,true))
    plr:SetAttribute('Cluckers_FirstDelivery',true)
    run.RenderStepped:emit(.1)
    assert(button.Visible and not guide.Visible)
    local initialFocus = new('TextButton')
    guiService.SelectedObject = initialFocus
    assert(controls[1](nil,begin,{KeyCode=key.ButtonY})==result.Sink)
    assert(menu.Visible and guiService.SelectedObject==menu.Route1)
    assert(menu.Route1.NextSelectionDown==menu.Route2 and menu.Route1.NextSelectionUp==menu.Route5)
    guiService.SelectedObject = menu.Route3
    local cashBefore, sticksBefore = stats.Cash.Value,stats.Drumsticks.Value
    menu.Route3.Activated:emit()
    run.RenderStepped:emit(.1)
    assert(not menu.Visible and guiService.SelectedObject==initialFocus)
    assert(guide.Visible and guide.Text:find('Waypoint: Roost Motor Works',1,true))
    assert(ring.Position==map.Garage.Position and beacon.Enabled and anchor.Position==pins.Garage.Value)
    local names = {'Cluckers Farm','KFS Sell Bay','Garage','Savings Drive-through'}
    for i, pinName in names do
        assert(controls[1](nil,begin,{KeyCode=key.M})==result.Sink and menu.Visible)
        menu['Route'..i].Activated:emit()
        root.CFrame = roblox.CFrame.new(pins[pinName].Value)
        run.RenderStepped:emit(.1)
        assert(not menu.Visible and ring.Visible and ring.Position==map[pinName].Position)
        assert(guide.Text:find('0 studs away',1,true) and not beacon.Enabled,'nearby route covers the prompt')
    end
    button.Activated:emit()
    menu.Route5.Activated:emit()
    run.RenderStepped:emit(.1)
    assert(not guide.Visible and not ring.Visible and not beacon.Enabled)
    button.Activated:emit()
    menu.Route1.Activated:emit()
    button.Activated:emit()
    plr.CharacterAdded:emit(plr.Character)
    run.RenderStepped:emit(.1)
    assert(not menu.Visible and not guide.Visible and button.Visible and plr:GetAttribute('Cluckers_FirstDelivery'))
    assert(stats.Cash.Value==cashBefore and stats.Drumsticks.Value==sticksBefore)
end
root.CFrame = atBay
run.RenderStepped:emit(.1)
assert(map.Heading.Visible and math.abs(map.Heading.Position.Y.Scale-.7) < .001)
assert(math.abs(map.Heading.Rotation-90) < .01)
plr.Character = nil
run.RenderStepped:emit(.1)
assert(not map.Heading.Visible)
input.TouchEnabled = true
local mobileGui = new('PlayerGui')
players.LocalPlayer = setmetatable({_children={mobileGui,scripts},_attrs={},ClassName='Player'},mt)
eval(source,'client touch')
local touchHud = assert(mobileGui.CluckersHud)
assert(touchHud.TownMap.AnchorPoint.Y == 0 and not touchHud.Savings.Visible)
local mapRight = touchHud.TownMap.Position.X.Offset+touchHud.TownMap.Size.X.Offset
local walletLeftAt320 = 320+touchHud.Wallet.Position.X.Offset-touchHud.Wallet.Size.X.Offset
assert(mapRight < walletLeftAt320, 'map and account panels overlap at 320px')
do
    local button, menu = assert(touchHud.RouteMenuButton),assert(touchHud.RouteMenu)
    players.LocalPlayer:SetAttribute('Cluckers_FirstDelivery',true)
    run.RenderStepped:emit(.1)
    button.Activated:emit()
    assert(button.Text=='Close routes' and menu.Visible)
    assert(menu.Size.X.Offset+menu.Position.X.Offset < 320 and menu.Size.Y.Offset+menu.Position.Y.Offset < 320)
    assert(touchHud.TownMap.Size.Y.Offset+touchHud.TownMap.Position.Y.Offset < button.Position.Y.Offset)
    assert(button.Size.Y.Offset+button.Position.Y.Offset < menu.Position.Y.Offset)
    local links = {{3,2,1,4},{1,3,2,5},{2,1,3,3},{5,5,1,4},{4,4,2,5}}
    for i, expected in links do
        local route = menu['Route'..i]
        assert(route.Position.X.Offset+route.Size.X.Offset < menu.Size.X.Offset)
        assert(route.Position.Y.Offset+route.Size.Y.Offset < menu.Size.Y.Offset)
        assert(route.NextSelectionUp==menu['Route'..expected[1]], 'wrong up from route '..i)
        assert(route.NextSelectionDown==menu['Route'..expected[2]], 'wrong down from route '..i)
        assert(route.NextSelectionLeft==menu['Route'..expected[3]], 'wrong left from route '..i)
        assert(route.NextSelectionRight==menu['Route'..expected[4]], 'wrong right from route '..i)
    end
    menu.Route1.Activated:emit()
    run.RenderStepped:emit(.1)
    assert(not menu.Visible and not touchHud.FirstDelivery.Visible,'no pointer without character')
    local guiService = services.GuiService
    local controls = assert(services.ContextActionService.CluckersTownRoutes)
    local initialFocus = new('TextButton')
    guiService.SelectedObject = initialFocus
    local gamepad = {KeyCode=roblox.Enum.KeyCode.ButtonY}
    local begin = roblox.Enum.UserInputState.Begin
    controls[1](nil,begin,gamepad)
    assert(menu.Visible and guiService.SelectedObject==menu.Route1)
    guiService.SelectedObject = menu.Route1.NextSelectionRight.NextSelectionDown
    assert(guiService.SelectedObject==menu.Route5)
    menu.Route5.Activated:emit()
    assert(not menu.Visible and guiService.SelectedObject==initialFocus)
end
print('Town routes passed: tutorial gate, four destinations, proximity, clear/respawn, controller focus and every two-column direction')
print('HUD passed: separate wallet and savings, guide clearance, missing stats, restored compact layout and narrow touch placement')
print('map smoke passed: six roads, visible canal under crossing, ten landmarks, heading and respawn')

local town = assert(workspace['Cluckers Town'])
local pad = assert(town['Car Pickup'])
local function addDriver(name)
    local driver = named('Player',players,name)
    driver.Character = new('Model',workspace)
    local driverRoot = named('Part',driver.Character,'HumanoidRootPart')
    local hum = new('Humanoid',driver.Character)
    hum.Health = 100
    driverRoot.CFrame = pad.CFrame
    players.PlayerAdded:emit(driver)
    driver.leaderstats.Cash.Value, driver.leaderstats.Drumsticks.Value = 100,0
    return driver,driverRoot,hum
end
local driver,driverRoot,driverHum = addDriver('Driver')
local passenger,passengerRoot,passengerHum = addDriver('Passenger')
local rival,_,rivalHum = addDriver('Rival')
do
    local bank = assert(town['Roost Savings'])
    local lane, shell = bank['Savings Drive-through'],bank['Bank Shell']
    local deposit,withdraw = bank['Deposit Teller'],bank['Withdrawal Teller']
    local road = town['Main Street']
    local roadEdge = road.Position.X-road.Size.X/2
    assert(pins[lane.Name].Value==lane.Position and lane.Size.X>=9)
    assert(shell.CanCollide~=false and shell.CanQuery~=false)
    assert(shell.Position.X+shell.Size.X/2 < lane.Position.X-lane.Size.X/2)
    assert(roadEdge > lane.Position.X+lane.Size.X/2)
    local roof = assert(imported:FindFirstChild('Roost Savings Copper Roof'), 'missing bank roof mesh')
    assert(not bank:FindFirstChild('Copper Roof Cap'),'legacy bank roof slab')
    assert(roof:IsA('MeshPart') and roof.MeshContent==imported['Cluckers Barn Roof'].MeshContent)
    assert(roof.Anchored and not roof.CanCollide and not roof.CanTouch and not roof.CanQuery)
    assert(roof.Material==roblox.Enum.Material.Metal and roof.Color==roblox.Color3.fromRGB(151,91,56))
    assert(roof.CFrame.RightVector.X>.99 and roof.CFrame.UpVector.Y>.99 and roof.CFrame.LookVector.Z<-.99)
    local center, half = roof.CFrame.Position, roof.Size/2
    local wallTop, eave = shell.Position.Y+shell.Size.Y/2, center.Y-half.Y
    assert(center.X==shell.Position.X and center.Z==shell.Position.Z,'bank roof misaligned')
    assert(roof.Size.X-shell.Size.X>1 and roof.Size.Z-shell.Size.Z>1,'bank roof must cover every eave')
    assert(eave<wallTop and wallTop-eave<.18,'bank roof does not meet walls')
    assert(center.X+half.X<lane.Position.X-lane.Size.X/2,'eaves extend into drive-through lane')
    local canopy = bank['Teller Canopy']
    assert(eave>canopy.Position.Y+canopy.Size.Y/2+1,'bank roof overlaps canopy')
    for _, pair in {{'SAVE CASH',deposit},{'WITHDRAW CASH',withdraw}} do
        local sign = assert(bank:FindFirstChild(pair[1]..' Plaque'))
        local gui = assert(sign.SurfaceGui)
        assert(gui.Face==roblox.Enum.NormalId.Right and gui.TextLabel.Text==pair[1] and gui.TextLabel.TextScaled)
        assert(sign.Position.Z==pair[2].Position.Z and sign.Position.X>shell.Position.X+shell.Size.X/2)
        assert(sign.Position.Y-sign.Size.Y/2>4.71 and sign.Position.Y+sign.Size.Y/2<canopy.Position.Y-canopy.Size.Y/2)
        assert(sign.Position.X+sign.Size.X/2<lane.Position.X-lane.Size.X/2)
    end
    assert(bank['SAVE CASH Plaque'].Color~=bank['WITHDRAW CASH Plaque'].Color)
    print('Roost Savings art passed: fitted copper eaves, distinct teller signage and open drive-through')
    local aprons,lamps = 0,0
    for _, p in bank:GetChildren() do
        if p~=shell then assert(not p.CanCollide and not p.CanQuery and not p.CanTouch,p.Name) end
        if p.Name=='Driveway Apron' then
            aprons += 1
            assert(p.Position.X-p.Size.X/2 < lane.Position.X and p.Position.X+p.Size.X/2 > roadEdge)
        elseif p.Name=='Teller Lamp' then
            lamps += 1
            assert(p.PointLight.Brightness>0)
        end
    end
    assert(aprons==2 and lamps==2 and bank['Bank Sign'].SurfaceGui.Face==roblox.Enum.NormalId.Right)
    assert(deposit.ProximityPrompt.MaxActivationDistance==6.5 and withdraw.ProximityPrompt.MaxActivationDistance==6.5)
    local wallet = driver.leaderstats.Cash
    deposit.ProximityPrompt.Triggered:emit(driver)
    assert(wallet.Value==100 and driver:GetAttribute('Cluckers_Savings')==nil,'distant teller transferred cash')
    driverRoot.CFrame = roblox.CFrame.new(lane.Position.X,2.8,deposit.Position.Z)
    driverHum.Health = 0
    deposit.ProximityPrompt.Triggered:emit(driver)
    assert(wallet.Value==100,'dead player used teller')
    driverHum.Health = 100
    for _=1,5 do deposit.ProximityPrompt.Triggered:emit(driver) end
    assert(wallet.Value==0 and driver:GetAttribute('Cluckers_Savings')==100)
    assert(passenger.leaderstats.Cash.Value==100 and not passenger:GetAttribute('Cluckers_Savings'))
    driverRoot.CFrame = roblox.CFrame.new(lane.Position.X,2.8,withdraw.Position.Z)
    passengerRoot.CFrame = driverRoot.CFrame
    withdraw.ProximityPrompt.Triggered:emit(passenger)
    assert(passenger.leaderstats.Cash.Value==100,'withdrawal used another wallet')
    for _=1,5 do withdraw.ProximityPrompt.Triggered:emit(driver) end
    assert(wallet.Value==100 and driver:GetAttribute('Cluckers_Savings')==0)
    driverRoot.CFrame = roblox.CFrame.new(lane.Position.X,2.8,deposit.Position.Z)
    wallet.Value = 12
    deposit.ProximityPrompt.Triggered:emit(driver)
    assert(wallet.Value==0 and driver:GetAttribute('Cluckers_Savings')==12)
    driverRoot.CFrame = roblox.CFrame.new(lane.Position.X,2.8,withdraw.Position.Z)
    withdraw.ProximityPrompt.Triggered:emit(driver)
    assert(wallet.Value==12 and driver:GetAttribute('Cluckers_Savings')==0)
    wallet.Value = 100
    driverRoot.CFrame,passengerRoot.CFrame = pad.CFrame,pad.CFrame
    print('bank passed: clear two-ended drive-through, HUD pin, capped session transfers, exact range and player isolation')
end
local bay = town['KFS Sell Bay']
passenger.leaderstats.Drumsticks.Value = 2
bay.ProximityPrompt.Triggered:emit(passenger)
assert(passenger.leaderstats.Drumsticks.Value==2 and not passenger:GetAttribute('Cluckers_FirstDelivery'),'distant sale completed')
passenger.leaderstats.Drumsticks.Value = 0
passengerRoot.CFrame = bay.CFrame
bay.ProximityPrompt.Triggered:emit(passenger)
assert(passenger.leaderstats.Cash.Value==100 and not passenger:GetAttribute('Cluckers_FirstDelivery'),'empty sale completed')
assert(#saleReceipts==0,'rejected sale sent a receipt')
passengerRoot.CFrame = pad.CFrame
pad.ProximityPrompt.Triggered:emit(driver)
pad.ProximityPrompt.Triggered:emit(rival)
local car, otherCar = assert(town['Driver Car']),assert(town['Rival Car'])
assert(driverHum.SeatPart:GetAttribute('CluckersSeat')=='Driver')
assert(rivalHum.SeatPart:GetAttribute('CluckersSeat')=='Driver')
assert((car:GetPivot().Position-otherCar:GetPivot().Position).Magnitude>=11)
assert(car.Chassis.Transparency==1 and car.Chassis.CanCollide~=false)
local trimCounts = {}
for _, child in car:GetChildren() do
    if child.CanQuery==false then
        assert(child.CanTouch==false and child.CanCollide==false)
        trimCounts[child.Name]=(trimCounts[child.Name] or 0)+1
    end
end
assert(trimCounts['Wheel rim']==4 and trimCounts['Headlamp']==2 and trimCounts['Sloped glazing']==2)
local shell, otherShell = assert(car['Rally body']),assert(otherCar['Rally body'])
assert(trimCounts['Rally body']==1 and not car['Tapered end'] and shell~=otherShell and shell~=mockShell)
assert(shell:IsA('MeshPart') and shell.MeshContent==mockShell.MeshContent and shell.Anchored)
local shellOffset = roblox.Vector3.new(0,-.035,-.01)
local function checkShellPose()
    local pose = car.Chassis.CFrame:ToObjectSpace(shell.CFrame)
    assert((pose.Position-shellOffset).Magnitude<.001 and pose.LookVector.Z<-.999)
    for _, axis in {'X','Y','Z'} do
        assert(math.abs(pose.Position[axis])+shell.Size[axis]/2 < car.Chassis.Size[axis]/2, 'visual shell exceeds collision envelope at '..axis)
    end
end
checkShellPose()
local glass, neon = roblox.Enum.Material.Glass,roblox.Enum.Material.Neon
local function expectLamps(active,braking,reversing)
    local heads,tails,reverse = 0,0,0
    for _, lamp in car:GetChildren() do
        if lamp.Name=='Headlamp' then
            heads += 1
            assert(lamp.SpotLight.Enabled==active and lamp.SpotLight.Face==roblox.Enum.NormalId.Front)
            assert(lamp.SpotLight.Range==30 and lamp.Material==(active and neon or glass))
        elseif lamp.Name=='Tail lamp' then
            tails += 1
            local expected = braking and roblox.Color3.fromRGB(255,49,36)
                or (active and roblox.Color3.fromRGB(177,41,46) or roblox.Color3.fromRGB(92,25,29))
            assert(lamp.Color==expected and lamp.Material==(active and neon or glass))
        elseif lamp.Name=='Reverse lens' then
            reverse += 1
            assert(lamp.Material==(reversing and neon or glass))
        end
        if lamp.Name=='Headlamp' or lamp.Name=='Tail lamp' or lamp.Name=='Reverse lens' then
            assert(not lamp.CanCollide and not lamp.CanTouch and not lamp.CanQuery)
        end
    end
    assert(heads==2 and tails==2 and reverse==2)
end
expectLamps(false,false,false)
local gunnerSeat
for _, child in car:GetChildren() do
    if child:GetAttribute('CluckersSeat')=='Gunner' then gunnerSeat=child end
end
assert(gunnerSeat)
local driverSeat = assert(car['Driver Seat'])
local boardGunner, boardDriver = gunnerSeat.ProximityPrompt,driverSeat.ProximityPrompt
assert(not gunnerSeat.CanTouch and not driverSeat.CanTouch)
assert(boardGunner.Enabled and not boardDriver.Enabled and boardGunner.MaxActivationDistance==7 and not boardGunner.RequiresLineOfSight)
local coopDrive = replicated.CluckersDrive.OnServerEvent
local parked = car:GetPivot()
local function leaveSeat(h,s)
    s.Occupant,h.SeatPart = nil,nil
    s:GetPropertyChangedSignal('Occupant'):emit()
end
passengerRoot.CFrame = gunnerSeat.CFrame*roblox.CFrame.new(0,0,30)
boardGunner.Triggered:emit(passenger)
assert(not passengerHum.SeatPart,'distant guest boarded')
for _, direction in {1,-1} do
    coopDrive:emit(driver,direction,0)
    run.Heartbeat:emit(.1)
    passengerRoot.CFrame = gunnerSeat.CFrame
    boardGunner.Triggered:emit(passenger)
    assert(not boardGunner.Enabled and not passengerHum.SeatPart,'guest boarded a moving car')
    coopDrive:emit(driver,0,0)
    run.Heartbeat:emit(.1)
    assert(boardGunner.Enabled,'stop did not reopen the gunner seat')
end
car:PivotTo(parked)
leaveSeat(driverHum,driverSeat)
assert(boardDriver.Enabled and not boardGunner.Enabled)
passengerRoot.CFrame = gunnerSeat.CFrame
boardGunner.Triggered:emit(passenger)
boardDriver.Triggered:emit(passenger)
assert(not passengerHum.SeatPart and not driverSeat.Occupant,'guest boarded without the car owner')
driverRoot.CFrame = driverSeat.CFrame
boardDriver.Triggered:emit(driver)
assert(driverSeat.Occupant==driverHum and boardGunner.Enabled and not boardDriver.Enabled)
boardGunner.Triggered:emit(passenger)
assert(gunnerSeat.Occupant==passengerHum and passengerHum.SeatPart==gunnerSeat and not boardGunner.Enabled)
leaveSeat(driverHum,driverSeat)
driverRoot.CFrame = pad.CFrame
pad.ProximityPrompt.Triggered:emit(driver)
assert(town['Driver Car']==car and gunnerSeat.Occupant==passengerHum,'pickup replaced a car with a rider')
driverRoot.CFrame = driverSeat.CFrame
boardDriver.Triggered:emit(driver)
assert(driverSeat.Occupant==driverHum and gunnerSeat.Occupant==passengerHum)
leaveSeat(passengerHum,gunnerSeat)
assert(boardGunner.Enabled)
boardGunner.Triggered:emit(passenger)
assert(gunnerSeat.Occupant==passengerHum and not boardGunner.Enabled)
print('Co-op boarding passed: valid stops in either direction, owner re-entry, no distant boarding, and occupied-car protection')
local chicken = assert(town.Chicken)
local function nearestChicken()
    for _, bird in town:GetChildren() do
        if bird.Name=='Chicken' and (bird.Position-car:GetPivot().Position).Magnitude<35 then return bird end
    end
end
chicken = assert(nearestChicken())
assert(chicken.Beak.CanQuery and chicken.Eye.CanQuery==false and #chicken:GetChildren()==12)
local oldBeak = chicken.Beak.CFrame
run.Heartbeat:emit(.05)
assert(chicken.Beak.CFrame ~= oldBeak and (chicken.Beak.Position-chicken.Position).Magnitude < 2)
local drive, fire = replicated.CluckersDrive.OnServerEvent,replicated.CluckersFire.OnServerEvent
local start = car:GetPivot().Position
do
    local origin = car:GetPivot()
    fixedClock = 80
    for _, bad in {{'1',0},{1.01,0},{0,-1.01},{math.huge,0},{0,0/0},{1}} do
        drive:emit(driver,table.unpack(bad))
    end
    drive:emit(passenger,.125,.5)
    run.Heartbeat:emit(.1)
    assert((car:GetPivot().Position-origin.Position).Magnitude<.001,'invalid or passenger input moved the car')
    for _, direction in {1,-1} do
        drive:emit(driver,direction*.125,.5)
        run.Heartbeat:emit(.1)
        local expected = origin*roblox.CFrame.Angles(0,-.5*direction*3/8*1.8*.1,0)
            *roblox.CFrame.new(0,0,-direction*.3)
        local pose = car:GetPivot()
        assert((pose.Position-expected.Position).Magnitude<.001 and (pose.LookVector-expected.LookVector).Magnitude<.001,
            'partial throttle or steering was discarded')
        fixedClock += .4
        drive:emit(driver,1,math.huge)
        fixedClock += .06
        run.Heartbeat:emit(.1)
        assert((car:GetPivot().Position-pose.Position).Magnitude<.001,'invalid input refreshed the drive timeout')
        car:PivotTo(origin)
    end
    fixedClock = nil
    print('Analog driving passed: dead zone, proportional throttle and steering in both directions, keyboard endpoints, owner gate and stale timeout')
end
-- A passenger cannot steer the driver's car. The driver can drive it.
drive:emit(passenger,1,0)
run.Heartbeat:emit(.1)
assert((car:GetPivot().Position-start).Magnitude<.001)
drive:emit(driver,1,0)
for _ = 1,3 do run.Heartbeat:emit(.1) end
assert(car:GetPivot().Position.Z<start.Z)
checkShellPose()
print('rally shell passed: packaged mesh, separate per car, follows chassis and stays inside collision envelope')
closest = otherCar.Chassis
run.Heartbeat:emit(.1)
closest = nil
assert(rival.leaderstats.Cash.Value==80 and driver.leaderstats.Cash.Value==100 and passenger.leaderstats.Cash.Value==100)
assert(not town['Dropped Cash'],'crashes must not reward the attacker')
expectLamps(true,true,false)
drive:emit(driver,-1,0)
run.Heartbeat:emit(.1)
expectLamps(true,false,true)
drive:emit(driver,0,0)
run.Heartbeat:emit(.1)
expectLamps(true,true,false)
local driverSeat = driverHum.SeatPart
driverSeat.Occupant,driverHum.SeatPart = nil,nil
driverSeat:GetPropertyChangedSignal('Occupant'):emit()
run.Heartbeat:emit(.1)
expectLamps(false,false,false)
driverSeat:Sit(driverHum)
run.Heartbeat:emit(.1)
expectLamps(true,false,false)
print('vehicle lighting passed: both beams, running/brake/reverse lenses, parking, and inert trim')
rayHit = chicken.Beak
fire:emit(driver,chicken.Beak.Position)
assert(rayCount==0,'driver has not bought a mount')
fire:emit(passenger,chicken.Beak.Position)
assert(rayCount==1 and not chicken.Parent)
local loot = assert(town.Drumstick)
assert(loot['Bone Shank'] and not loot.CanCollide and not loot.CanTouch and not loot.CanQuery)
local tips = 0
for _, piece in loot:GetChildren() do
    if piece.Name=='Bone Tip' then
        assert(not piece.CanCollide and not piece.CanTouch and not piece.CanQuery)
        tips += 1
    end
end
assert(tips==2)
passengerRoot.CFrame = loot.CFrame
loot.ProximityPrompt.Triggered:emit(passenger)
assert(passenger.leaderstats.Drumsticks.Value==1 and not loot.Parent and not town['Golden Crumbs Burst'])
passengerRoot.CFrame = town['KFS Sell Bay'].CFrame
town['KFS Sell Bay'].ProximityPrompt.Triggered:emit(passenger)
assert(passenger.leaderstats.Drumsticks.Value==0 and passenger.leaderstats.Cash.Value==110)
assert(passenger:GetAttribute('Cluckers_FirstDelivery')==true and not driver:GetAttribute('Cluckers_FirstDelivery'))
assert(#saleReceipts==1 and saleReceipts[1][1]==passenger and saleReceipts[1][2]==1 and saleReceipts[1][3]==10 and saleReceipts[1][4]==110)
town['KFS Sell Bay'].ProximityPrompt.Triggered:emit(passenger)
assert(#saleReceipts==1 and passenger.leaderstats.Cash.Value==110,'repeat empty sale paid or sent a receipt')
passenger.leaderstats.Drumsticks.Value = 3
town['KFS Sell Bay'].ProximityPrompt.Triggered:emit(passenger)
assert(#saleReceipts==2 and saleReceipts[2][1]==passenger and saleReceipts[2][2]==3 and saleReceipts[2][3]==30 and saleReceipts[2][4]==140)
passenger.leaderstats.Cash.Value = 110 -- Preserve the starting balance of later checks.
print('KFS receipt passed: seller only, accurate count and payment, rejects empty/distant sales, restores the hint')
print('delivery guide passed: car to farm to KFS; only the player who made a real sale completes it')
print('co-op logic smoke passed: separated chassis and trim, car spawns, gunner-only pickup shot, victim-only crash debit, and KFS sale')
local wallet = passenger.leaderstats.Cash
local function visit(bayName, price, upgrade)
    local station = assert(workshop[bayName])
    local original = wallet.Value
    passengerRoot.CFrame = pad.CFrame
    station.ProximityPrompt.Triggered:emit(passenger)
    assert(wallet.Value == original and not passenger:GetAttribute(upgrade),'distant upgrade accepted')
    passengerRoot.CFrame = station.CFrame
    wallet.Value = price - 1
    station.ProximityPrompt.Triggered:emit(passenger)
    assert(wallet.Value == price-1 and not passenger:GetAttribute(upgrade),'unaffordable upgrade accepted')
    wallet.Value = price+1
    station.ProximityPrompt.Triggered:emit(passenger)
    assert(wallet.Value == 1 and passenger:GetAttribute(upgrade),'upgrade did not charge expected price')
    wallet.Value = original
    station.ProximityPrompt.Triggered:emit(passenger)
    assert(wallet.Value == original,'owned upgrade charged twice')
end
visit('Speed',30,'Cluckers_speed')
visit('Armor',40,'Cluckers_armor')
visit('Roof Plunger',60,'Cluckers_roof')
print('workshop integration passed: three lit bays outside Main Street, inert trim, live map pin, paid upgrades and repeat protection')

local function selectPaint(name, actor, root, near)
    local swatch = assert(workshop[name])
    root.CFrame = near and swatch.CFrame or pad.CFrame
    swatch.ProximityPrompt.Triggered:emit(actor)
end
local driverCash = driver.leaderstats.Cash
local originalPaint, chassisColor = car['Rally body'].Color, car.Chassis.Color
local copper = roblox.Color3.fromRGB(188,87,52)
driverCash.Value = 19
selectPaint('Sunset Copper',driver,driverRoot,true)
assert(driverCash.Value == 19 and car['Rally body'].Color == originalPaint,'unaffordable paint applied')
driverCash.Value = 30
selectPaint('Sunset Copper',driver,driverRoot,false)
assert(driverCash.Value == 30 and car['Rally body'].Color == originalPaint,'distant paint applied')
selectPaint('Sunset Copper',driver,driverRoot,true)
assert(driverCash.Value == 10 and car['Rally body'].Color == copper and car['Painted roof'].Color == copper)
assert(car.Chassis.Color == chassisColor and otherCar['Rally body'].Color == originalPaint,'paint changed another car or the chassis')
selectPaint('Roost Teal',driver,driverRoot,true)
assert(driverCash.Value == 10 and car['Rally body'].Color == originalPaint)
selectPaint('Sunset Copper',driver,driverRoot,true)
assert(driverCash.Value == 10 and car['Rally body'].Color == copper,'owned paint charged again')
leaveSeat(passengerHum,gunnerSeat)
leaveSeat(driverHum,driverSeat)
driverRoot.CFrame = pad.CFrame
pad.ProximityPrompt.Triggered:emit(driver)
local paintedReplacement = assert(town['Driver Car'])
assert(paintedReplacement ~= car and not car.Parent and paintedReplacement['Rally body'].Color == copper)
print('paint integration passed: proximity and price, single unlock, isolated trim and retained paint on replacement')

for i=1,4 do
    local name = 'House '..i
    local cottage = assert(town[name])
    local floor, threshold = assert(cottage['Cottage Floor']),assert(cottage[name])
    assert(pins[name].Value == threshold.Position and threshold.Position.Z > floor.Position.Z+8)
    local front = 0
    for _, p in cottage:GetChildren() do
        if p.Name == 'Front Wall' then
            front += 1
            assert(p.Material == roblox.Enum.Material.Brick and p.CanCollide ~= false)
            assert(math.abs(p.Position.X-floor.Position.X)-p.Size.X/2 > 2.39,'doorway is obstructed')
        end
    end
    local lintel = assert(cottage['Door Lintel'])
    assert(lintel.Position.Y-lintel.Size.Y/2 > 5.3 and front==2)
end
local cottage = town['House 1']
local claim, furnish, coop = cottage['House 1'],cottage['Furnishing Spot'],cottage['Indoor Coop']
local houseOwner, ownerRoot = addDriver('Resident')
local guest, guestRoot = addDriver('Guest')
local function use(mark, actor, actorRoot)
    actorRoot.CFrame = mark.CFrame
    mark.ProximityPrompt.Triggered:emit(actor)
end
local function birdsInside()
    local count = 0
    local center = cottage['Cottage Floor'].Position
    for _, bird in town:GetChildren() do
        if bird.Name=='Chicken' and math.abs(bird.Position.X-center.X)<7 and math.abs(bird.Position.Z-center.Z)<5.5 then
            count += 1
        end
    end
    return count
end
local ownerCash, guestCash = houseOwner.leaderstats.Cash,guest.leaderstats.Cash
assert(not furnish.ProximityPrompt.Enabled and not coop.ProximityPrompt.Enabled)
use(coop,houseOwner,ownerRoot)
assert(not cottage['Nesting Coop'] and ownerCash.Value==100)
use(claim,houseOwner,ownerRoot)
assert(ownerCash.Value==50 and cottage:GetAttribute('Owner')=='Resident' and furnish.ProximityPrompt.Enabled)
use(claim,guest,guestRoot)
use(town['House 2']['House 2'],houseOwner,ownerRoot)
use(furnish,guest,guestRoot)
assert(guestCash.Value==100 and ownerCash.Value==50 and not town['House 2']:GetAttribute('Owner'))
assert(not cottage['Furnished Interior'])
ownerCash.Value = 24
use(furnish,houseOwner,ownerRoot)
assert(ownerCash.Value==24 and not cottage['Furnished Interior'])
ownerCash.Value = 50
use(furnish,houseOwner,ownerRoot)
local furniture = assert(cottage['Furnished Interior'])
local rug = assert(furniture['Woven Rug'])
local firstColor = rug.Color
assert(ownerCash.Value==25 and cottage:GetAttribute('DecorTheme')=='Farmhouse')
assert(furnish.ProximityPrompt.Enabled and furnish.ProximityPrompt.ActionText=='Change style (free)')
local floor = cottage['Cottage Floor']
for _, piece in furniture:GetChildren() do
    assert(not piece.CanCollide and not piece.CanTouch and not piece.CanQuery, piece.Name)
    assert(piece.Position.X-piece.Size.Magnitude/2 > floor.Position.X, 'furniture intrudes into the center or coop')
    assert(piece.Position.X+piece.Size.Magnitude/2 < floor.Position.X+7.8, 'furniture exceeds side wall')
    assert(math.abs(piece.Position.Z-floor.Position.Z)+piece.Size.Z/2 < 5.8, 'furniture exceeds end wall')
end
use(furnish,guest,guestRoot)
ownerRoot.CFrame = furnish.CFrame * roblox.CFrame.new(0,0,20)
furnish.ProximityPrompt.Triggered:emit(houseOwner)
assert(cottage:GetAttribute('DecorTheme')=='Farmhouse' and rug.Color==firstColor and guestCash.Value==100)
use(furnish,houseOwner,ownerRoot)
local canalColor = rug.Color
assert(cottage:GetAttribute('DecorTheme')=='Canalside' and canalColor~=firstColor)
use(furnish,houseOwner,ownerRoot)
assert(cottage:GetAttribute('DecorTheme')=='Sunset' and rug.Color~=canalColor and rug.Color~=firstColor)
use(furnish,houseOwner,ownerRoot)
assert(cottage:GetAttribute('DecorTheme')=='Farmhouse' and rug.Color==firstColor)
assert(ownerCash.Value==25 and cottage['Furnished Interior']==furniture and #furniture:GetChildren()==8)
assert(not town['House 2']:GetAttribute('DecorTheme'))
print('cottage decor passed: one purchase, three free styles, range and ownership, no added collision')
use(coop,houseOwner,ownerRoot)
assert(ownerCash.Value==25 and not cottage['Nesting Coop'])
ownerCash.Value = 60
use(coop,houseOwner,ownerRoot)
use(coop,houseOwner,ownerRoot)
assert(ownerCash.Value==15 and birdsInside()==1 and not coop.ProximityPrompt.Enabled)
local floorCenter = cottage['Cottage Floor'].Position
local coopBird
for _, bird in town:GetChildren() do
    if bird.Name=='Chicken' and (bird.Position-floorCenter).Magnitude<7 then coopBird=bird end
end
assert(coopBird, 'coop chicken did not spawn in the aisle')
local feet, wings = {},{}
for _, visual in coopBird:GetChildren() do
    if visual.Name=='Foot' then table.insert(feet,visual) end
    if visual.Name=='Wing' then table.insert(wings,visual) end
end
assert(#feet==2 and #wings==2)
local firstWing = coopBird.CFrame:ToObjectSpace(wings[1].CFrame).UpVector
local beakRelative = coopBird.Head.CFrame:ToObjectSpace(coopBird.Beak.CFrame).Position
local leftRaised,rightRaised,wingChanged = false,false,false
local startClock = os.clock()
for frame=1,60 do
    fixedClock = startClock + frame*.1
    run.Heartbeat:emit(.1)
    local a,b = feet[1].Position.Y,feet[2].Position.Y
    leftRaised = leftRaised or a-b>.12
    rightRaised = rightRaised or b-a>.12
    local plantedHeight = floorCenter.Y + cottage['Cottage Floor'].Size.Y/2 + .14
    assert(math.abs(math.min(a,b)-plantedHeight)<.001,'planted foot floats with body')
    local wingUp = coopBird.CFrame:ToObjectSpace(wings[1].CFrame).UpVector
    wingChanged = wingChanged or (wingUp-firstWing).Magnitude>.05
    assert((coopBird.Head.CFrame:ToObjectSpace(coopBird.Beak.CFrame).Position-beakRelative).Magnitude<.001)
    assert(math.abs(coopBird.Position.X-(floorCenter.X-3.5))<=.901)
    assert(math.abs(coopBird.Position.Z-(floorCenter.Z+2.35))<=.551)
    for _, visual in coopBird:GetChildren() do
        -- Bound the whole component, not just its center, against the wall and shelf.
        local radius = math.max(visual.Size.X,visual.Size.Y,visual.Size.Z)/2
        local dx,dz = visual.Position.X-floorCenter.X, visual.Position.Z-floorCenter.Z
        assert(dx-radius>-7.58 and dx+radius<0 and dz-radius>-2.24 and dz+radius<5.78)
        assert(not visual.CanCollide and not visual.CanTouch)
    end
end
fixedClock = nil
assert(leftRaised and rightRaised and wingChanged and birdsInside()==1)
print('chicken gait passed: alternating ground-contact steps, moving wings, attached beak and coop clearance')
local booth = assert(town['KFS Golden Crumbs'])
local key = 'Cluckers_GoldenCrumbs'
use(booth,houseOwner,ownerRoot)
assert(ownerCash.Value==15 and not houseOwner:GetAttribute(key),'effect was unaffordable')
ownerCash.Value = 30
ownerRoot.CFrame = pad.CFrame
booth.ProximityPrompt.Triggered:emit(houseOwner)
assert(ownerCash.Value==30 and not houseOwner:GetAttribute(key),'effect bought outside prompt range')
use(booth,houseOwner,ownerRoot)
assert(ownerCash.Value==5 and houseOwner:GetAttribute(key) and not guest:GetAttribute(key))
use(booth,houseOwner,ownerRoot)
assert(ownerCash.Value==5 and houseOwner:GetAttribute(key)==false)
use(booth,houseOwner,ownerRoot)
assert(ownerCash.Value==5 and houseOwner:GetAttribute(key)==true,'repeat equip should be free')
local station = cottage['Nesting Coop']['Toy Plunger Station']
use(station,guest,guestRoot)
ownerRoot.CFrame = station.CFrame*roblox.CFrame.new(10,0,0)
station.ProximityPrompt.Triggered:emit(houseOwner)
assert(birdsInside()==1)
local before = #delayed
use(station,houseOwner,ownerRoot)
use(station,houseOwner,ownerRoot)
assert(birdsInside()==0 and #delayed==before+1)
local interiorPickup = assert(town.Drumstick)
assert((interiorPickup.Position-cottage['Cottage Floor'].Position).Magnitude<5)
use(interiorPickup,guest,guestRoot)
assert(interiorPickup.Parent==town and guest.leaderstats.Drumsticks.Value==0,'visitor collected owner loot')
use(interiorPickup,houseOwner,ownerRoot)
assert(houseOwner.leaderstats.Drumsticks.Value==1 and not interiorPickup.Parent)
local cleanup = debrisQueue[#debrisQueue]
assert(cleanup[1]==town['Golden Crumbs Burst'] and cleanup[2]==.36)
assert(#cleanup[1]:GetChildren()==6)
for _, crumb in cleanup[1]:GetChildren() do
    assert(crumb.Material==roblox.Enum.Material.Neon and not crumb.CanCollide and not crumb.CanTouch and not crumb.CanQuery)
end
print('pickup integration passed: shaped drumsticks, owner-only coop loot and earned cosmetic with timed cleanup')
delayed[before+1]()
assert(birdsInside()==1)
use(station,houseOwner,ownerRoot)
assert(#delayed==before+2)
players.PlayerRemoving:emit(houseOwner)
assert(not cottage:GetAttribute('Owner') and not cottage['Nesting Coop'] and not cottage['Furnished Interior'])
assert(not cottage:GetAttribute('DecorTheme') and furnish.ProximityPrompt.ActionText=='Furnish for $25')
assert(furnish.ProximityPrompt.ObjectText=='Furnishing Spot')
assert(claim.ProximityPrompt.Enabled and not coop.ProximityPrompt.Enabled and not furnish.ProximityPrompt.Enabled)
use(claim,guest,guestRoot)
use(coop,guest,guestRoot)
assert(guestCash.Value==5 and birdsInside()==1)
use(cottage['Nesting Coop']['Toy Plunger Station'],guest,guestRoot)
assert(birdsInside()==0 and #delayed==before+3)
delayed[before+2]()
assert(birdsInside()==0,'stale respawn crossed a coop ownership change')
delayed[before+3]()
assert(birdsInside()==1)
players.PlayerRemoving:emit(guest)
assert(birdsInside()==0 and not cottage['Nesting Coop'] and claim.ProximityPrompt.Enabled)
print('cottage integration passed: four open entries, earned-cash claim/furnish/coop, owner-only pops, interior loot, and clean respawn/reclaim')
