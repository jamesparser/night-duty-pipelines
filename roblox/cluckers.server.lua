local Players = game:GetService('Players')
local RunService = game:GetService('RunService')
local rallyShell = game:GetService('ServerStorage'):WaitForChild('Cluckers Vehicle Art'):WaitForChild('Rally body')
local town = Instance.new('Folder', workspace)
town.Name = 'Cluckers Town'
local function part(parent, name, size, cf, color, shape, className)
    local p = Instance.new(className or 'Part')
    p.Name, p.Size, p.CFrame, p.Color = name, size, cf, Color3.fromRGB(table.unpack(color))
    p.Anchored = true
    if shape then p.Shape = shape end
    p.Parent = parent
    return p
end
local function sign(p, text)
    local gui = Instance.new('BillboardGui', p)
    gui.Size, gui.StudsOffset, gui.MaxDistance = UDim2.fromOffset(220, 44), Vector3.new(0, 4, 0), 140
    gui.AlwaysOnTop = true
    local label = Instance.new('TextLabel', gui)
    label.Size, label.BackgroundTransparency = UDim2.fromScale(1, 1), 1
    label.Text, label.TextScaled, label.TextColor3, label.TextStrokeTransparency = text, true, Color3.new(1,1,1), 0
end
for _, name in {'ArenaWallN','ArenaWallS','Baseplate'} do
    local old = workspace:FindFirstChild(name)
    if old then old:Destroy() end
end
local spawn = workspace:FindFirstChildWhichIsA('SpawnLocation')
if spawn then spawn.Transparency, spawn.CanCollide = 1, false end
local lighting = game:GetService('Lighting')
lighting.ClockTime, lighting.GlobalShadows = 16.4, true
local bloom = Instance.new('BloomEffect', lighting)
bloom.Intensity, bloom.Threshold = .2, 1.4
local atmosphere = Instance.new('Atmosphere', lighting)
atmosphere.Name = 'Roost Late Afternoon'
atmosphere.Color = Color3.fromRGB(219,229,242)
atmosphere.Decay = Color3.fromRGB(183,172,151)
atmosphere.Density, atmosphere.Haze, atmosphere.Glare = .23,.8,.06

-- Rounded terrain silhouettes beyond the flat playable grid. Keep one full
-- terrain voxel between any hill and the edge of the meadow at |x/z| = 120.
local terrain = assert(workspace:FindFirstChildOfClass('Terrain'))
for _, hill in {
    {-174,-14,-96,42}, {-161,-15,-36,33}, {-179,-18,25,47}, {-160,-18,90,31},
    {172,-16,-104,39}, {165,-16,-41,35}, {184,-17,24,48}, {162,-14,92,32},
    {-95,-17,-175,41}, {-26,-15,-159,31}, {36,-17,-184,49}, {104,-15,-164,36},
    {-98,-14,169,37}, {-38,-17,179,46}, {27,-18,167,38}, {96,-15,162,34},
} do
    terrain:FillBall(Vector3.new(hill[1],hill[2],hill[3]),hill[4],Enum.Material.Grass)
end
-- Leave a real opening in the meadow for the canal's terrain water.
for _, area in {{-28,0,184,240},{102,0,36,240},{74,-92,20,56},{74,92,20,56}} do
    part(town,'Meadow',Vector3.new(area[3],2,area[4]),CFrame.new(area[1],-1,area[2]),{84,126,77}).Material = Enum.Material.Grass
end
local mapData = Instance.new('Folder')
mapData.Name = 'CluckersMap'
local function marked(p, marker)
    local pin = Instance.new('Vector3Value')
    pin.Name, pin.Value = p.Name,p.Position
    pin:SetAttribute('Kind',marker)
    if marker == 'Road' or marker == 'Water' then pin:SetAttribute('Footprint',p.Size) end
    pin.Parent = mapData
    return p
end
local function detail(parent,name,size,x,y,z,color,material)
    local p = part(parent,name,size,CFrame.new(x,y,z),color)
    p.Material = material
    p.CanCollide, p.CanTouch, p.CanQuery = false,false,false
    return p
end
local asphalt, concrete = Enum.Material.Asphalt, Enum.Material.Concrete
local stripe = {255,208,92}
local function road(name,x,z,width,length,y)
    return marked(detail(town,name,Vector3.new(width,.1,length),x,y or (z==0 and 0 or -.01),z,{49,53,60},asphalt),'Road')
end
road('Main Street',0,0,30,238)
road('Farm Road',0,-78,234,21)
road('Market Road',0,78,234,21)
-- The two side roads close the route between the farm and market districts.
-- Keep the entire drivable width inside the car's world-edge limit.
for _, side in {-1,1} do
    local x = 99*side
    road(side < 0 and 'West Bypass' or 'East Bypass',x,0,18,138,-.006)
    for z = -60,60,12 do
        detail(town,'Bypass Center Dash',Vector3.new(.3,.02,4.5),x,.063,z,stripe,concrete)
        for _, edge in {-1,1} do
            detail(town,'Bypass Edge Stripe',Vector3.new(.16,.021,12),x+edge*8.25,.064,z,{227,227,211},concrete)
        end
    end
    for _, z in {-48,-24,0,24,48} do
        local reflector = detail(town,'Bypass Reflector',Vector3.new(.4,.55,.27),side*109,.275,z,{228,228,217},concrete)
        detail(town,'Reflector Cap',Vector3.new(.42,.12,.29),reflector.Position.X,.54,z,stripe,Enum.Material.Neon)
    end
    local wayfinder = detail(town,'Bypass Wayfinder',Vector3.new(.3,3.2,.3),side*88,1.6,-58,{68,79,75},Enum.Material.Metal)
    sign(wayfinder,'Farm Road  ↑  |  Market Road  ↓')
end
for z = -108,108,12 do
    if math.abs(math.abs(z)-78) > 12 then
        detail(town,'Lane Stripe',Vector3.new(.35,.02,4),0,.06,z,stripe,concrete)
    end
end
for _, z in {-78,78} do
    for x = -108,108,12 do
        if math.abs(x)>18 then detail(town,'Lane Stripe',Vector3.new(4,.02,.35),x,.06,z,stripe,concrete) end
    end
end
for _, x in {-17.5,17.5} do
    for _, z in {-101.5,0,101.5} do
        detail(town,'Pavement',Vector3.new(4.4,.23,z==0 and 134 or 26),x,.04,z,{146,148,142},concrete)
    end
end
local bay = marked(part(town,'KFS Sell Bay',Vector3.new(18,.1,17),CFrame.new(0,.12,48),{196,72,49}),'KFS')
sign(bay,'KFS | Sell for $10 each')
-- Original roadside storefront. Decorative glazing never intercepts plunger rays.
local storefront = part(town,'KFS Roost',Vector3.new(14,7,23),CFrame.new(-29,3.5,48),{224,208,179})
storefront.Material = Enum.Material.Brick
local red, cream = {137,42,35},{255,232,175}
-- The main roof is an authored MeshPart; the canopy stays separate.
detail(town,'Drive-through canopy',Vector3.new(5,.34,18),-20.35,5.1,48,red,Enum.Material.Metal)
for _, z in {41.5,54.5} do
    detail(town,'Window trim',Vector3.new(.21,3.2,5.1),-21.94,3.1,z,cream,Enum.Material.Metal)
    detail(town,'Window',Vector3.new(.22,2.85,4.75),-21.79,3.1,z,{58,103,114},Enum.Material.Glass)
end
local fascia = detail(town,'KFS Fascia',Vector3.new(.21,1.4,12),-21.5,6.15,48,red,Enum.Material.Metal)
local front = Instance.new('SurfaceGui',fascia)
front.Face, front.CanvasSize = Enum.NormalId.Right,Vector2.new(448,56)
local wordmark = Instance.new('TextLabel',front)
wordmark.Size, wordmark.BackgroundTransparency = UDim2.fromScale(1,1),1
wordmark.Text, wordmark.Font, wordmark.TextScaled = 'KFS  |  THE ROOST',Enum.Font.GothamBold,true
wordmark.TextColor3 = Color3.fromRGB(table.unpack(cream))

-- Read the sell bay from either driving direction without changing its payout area.
local delivery = Instance.new('Folder',town)
delivery.Name = 'KFS Delivery Lane'
bay.Material = asphalt
bay.Color = Color3.fromRGB(83,55,52)
bay.CanCollide, bay.CanTouch, bay.CanQuery = false,false,false
local laneX, laneZ, stripeY = bay.Position.X,bay.Position.Z,bay.Position.Y+bay.Size.Y/2+.025
for _, side in {-1,1} do
    local edgeX = laneX+side*(bay.Size.X/2-.42)
    detail(delivery,'Cream Lane Edge',Vector3.new(.19,.029,14),edgeX,stripeY,laneZ,cream,concrete)
    for _, z in {-5.9,5.9} do
        local marker = detail(delivery,'Lane Marker',Vector3.new(.64,.32,.91),edgeX,.32,laneZ+z,red,Enum.Material.Metal)
        detail(delivery,'Lane Reflector',Vector3.new(.39,.07,.64),marker.Position.X,.51,marker.Position.Z,cream,Enum.Material.Neon)
    end
end
for _, side in {-1,1} do
    for _, wing in {-1,1} do
        local chevron = detail(delivery,'Approach Chevron',Vector3.new(.32,.021,2.12),laneX+wing*.63,.077,laneZ+side*9.95,cream,concrete)
        chevron.CFrame = chevron.CFrame * CFrame.Angles(0,side*wing*.66,0)
    end
end
for _, z in {-5.4,5.4} do
    local fixture = detail(delivery,'Canopy Lamp',Vector3.new(1.65,.12,.38),-19.8,4.87,laneZ+z,cream,Enum.Material.Neon)
    local light = Instance.new('PointLight',fixture)
    light.Color, light.Range, light.Brightness = Color3.fromRGB(255,219,166),11,.55
end
local function prompt(p, text, fn)
    local q = Instance.new('ProximityPrompt',p)
    q.ActionText, q.ObjectText, q.MaxActivationDistance = text, p.Name, 12
    q.Triggered:Connect(function(player)
        local root = player.Character and player.Character:FindFirstChild('HumanoidRootPart')
        if root and (root.Position-p.Position).Magnitude <= q.MaxActivationDistance+2 then fn(player) end
    end)
    return q
end
local cars, chickens, loot = {}, {}, {}
local upgrades, lastShot = {}, {}
local blockers, houseFor = {storefront}, {}

-- Canal Crossing links the workshop district to East Bypass without touching Farm Road or Market Road.
-- A solid bridge carries avatars across real terrain water; rails also stop scripted cars.
do
    local canal = Instance.new('Folder',town)
    canal.Name = 'Canal Crossing'
    local terrain = workspace:FindFirstChildOfClass('Terrain')
    terrain.WaterColor = Color3.fromRGB(49,110,123)
    terrain.WaterTransparency,terrain.WaterWaveSize,terrain.WaterWaveSpeed = .3,.12,8
    terrain:FillBlock(CFrame.new(74,-10,0),Vector3.new(20,4,128),Enum.Material.Sand)
    local water = detail(canal,'Roost Canal',Vector3.new(20,.05,128),74,-4,0,{49,110,123},Enum.Material.SmoothPlastic)
    water.Transparency = 1
    marked(water,'Water')
    terrain:FillBlock(CFrame.new(water.Position),Vector3.new(water.Size.X,8,water.Size.Z),Enum.Material.Water)
    road('Canal Crossing Road',74,0,44,10,.052)
    local deck = part(canal,'Bridge Deck',Vector3.new(21,1.3,10),CFrame.new(74,-.6,0),{126,129,119})
    deck.Material = concrete
    local iron, blue = {49,67,68},{64,122,126}
    local function rail(name,x,z,w,d)
        local p = part(canal,name,Vector3.new(w,1.45,d),CFrame.new(x,.8,z),iron)
        p.Material = Enum.Material.Metal
        table.insert(blockers,p)
        detail(canal,'Turquoise Cap',Vector3.new(w+.09,.12,d+.09),x,1.55,z,blue,Enum.Material.Metal)
    end
    for _, direction in {-1,1} do
        -- The 4.4-stud opening fits an avatar and is smaller than the
        -- scripted car's 4.8-stud minimum collision envelope.
        for _, edge in {-1,1} do
            rail('Canal End Rail',74+6.35*edge,63.85*direction,8.3,.34)
        end
    end
    for _, side in {-1,1} do
        rail('Bridge Rail',74,side*5.14,21,.34)
        for _, direction in {-1,1} do
            rail('Canal Bank Rail',74+10.3*side,34.5*direction,.34,58.6)
            local lamp = detail(canal,'Bridge Lantern',Vector3.new(.35,.48,.35),74+9.4*side,2.05,5.14*direction,cream,Enum.Material.Neon)
            local glow = Instance.new('PointLight',lamp)
            glow.Range,glow.Brightness = 10,.45
        end
    end
    for x=55,94,6 do
        detail(canal,'Crossing Stripe',Vector3.new(2.3,.03,.2),x,.12,0,stripe,concrete)
    end
    -- Face each driver on approach. The board edges stay behind the road
    -- shoulder and the slim east post fits between the walk and East Bypass.
    local wayfinding = Instance.new('Folder',canal)
    wayfinding.Name = 'Bridge Wayfinding'
    for _, route in {{56,1,Enum.NormalId.Left,'East Bypass'},
                     {89.75,-1,Enum.NormalId.Right,'Roost Motor Works'}} do
        local x,z = route[1],6.8*route[2]
        detail(wayfinding,'Bridge Sign Post',Vector3.new(.26,2.5,.24),x,1.25,z,iron,Enum.Material.Metal)
        local board = detail(wayfinding,'Canal Crossing Plaque',Vector3.new(.23,1.25,3.05),x,2.48,z,{35,74,80},Enum.Material.Metal)
        local face = Instance.new('SurfaceGui',board)
        face.Face,face.CanvasSize,face.MaxDistance,face.LightInfluence = route[3],Vector2.new(336,136),65,.15
        local title = Instance.new('TextLabel',face)
        title.Name, title.Text, title.Font = 'Crossing Name','ROOST CANAL',Enum.Font.GothamBold
        title.Size,title.Position = UDim2.fromScale(.94,.38),UDim2.fromScale(.03,.08)
        title.TextColor3,title.TextScaled,title.BackgroundTransparency = Color3.fromRGB(255,232,175),true,1
        local destination = Instance.new('TextLabel',face)
        destination.Name,destination.Text,destination.Font = 'Destination',route[4],Enum.Font.GothamBold
        destination.Size,destination.Position = UDim2.fromScale(.94,.39),UDim2.fromScale(.03,.50)
        destination.TextColor3,destination.TextScaled,destination.BackgroundTransparency = Color3.fromRGB(249,247,234),true,1
    end

    -- Illuminated promenade on both banks, clear of the driveable approaches.
    -- Egress steps follow the canal to pedestrian gaps in the end rails.
    local promenade = Instance.new('Folder',canal)
    promenade.Name = 'Roost Canal Promenade'
    local boardColor, brass = {147,113,78},{237,177,77}
    for _, side in {-1,1} do
        local x = 74+13.15*side
        for _, direction in {-1,1} do
            local z = 34.5*direction
            detail(promenade,'Waterside Walk',Vector3.new(4.7,.12,57),x,.07,z,boardColor,Enum.Material.WoodPlanks)
            detail(promenade,'Walk Edge Inlay',Vector3.new(.1,.022,57),x+1.85*side,.139,z,brass,Enum.Material.Metal)
            for _, offset in {12,29,47} do
                local lightZ = (8+offset)*direction
                local stem = detail(promenade,'Bollard Stem',Vector3.new(.62,.25,.25),x+1.8*side,.5,lightZ,iron,Enum.Material.Metal)
                stem.Shape = Enum.PartType.Cylinder
                stem.CFrame *= CFrame.Angles(0,0,math.pi/2)
                local lamp = detail(promenade,'Path Bollard',Vector3.new(.23,.28,.28),stem.Position.X,.87,lightZ,cream,Enum.Material.Neon)
                lamp.Shape = Enum.PartType.Ball
                local light = Instance.new('PointLight',lamp)
                light.Color,light.Range,light.Brightness = Color3.fromRGB(255,211,141),7,.38
            end
        end
    end
    for _, direction in {-1,1} do
        -- Tops rise from the sand bed at -8 in sub-stud increments. At each
        -- canal end the last tread meets the meadow at exactly ground height.
        for i=1,10 do
            local top = -8+.8*i
            local bottom = -8.1
            local tread = part(promenade,'Canal Exit Step',Vector3.new(4,top-bottom,1.24),
                CFrame.new(74,(top+bottom)/2,direction*(52.4+1.2*i)),{129,132,116})
            tread.Material = concrete
            tread.CanTouch = false
            detail(promenade,'Step Safety Strip',Vector3.new(3.82,.026,.16),74,top+.014,
                tread.Position.Z-.47*direction,brass,Enum.Material.Metal)
        end
        -- Both end-rail openings stay centered over these steps.
    end
end

-- A roadside plaza gives the west end of Farm Road its own silhouette.
-- Tower cores and the fountain basin block cars; ornament stays out of collision and queries.
do
    local plaza = Instance.new('Folder',town)
    plaza.Name = 'Roost Square'
    local limestone, slate, glass = {196,184,162},{45,61,68},{77,122,145}
    local marker = marked(detail(plaza,'Roost Square',Vector3.new(51,.12,26),-62,.08,-101,limestone,concrete),'Plaza')
    local entrance = detail(plaza,'Plaza Access',Vector3.new(11,.09,10),-62,.047,-87.5,slate,asphalt)
    sign(entrance,'Roost Square')

    -- Round fountain sits behind the forecourt, between the two towers.
    -- Its low basin is the only physical piece; the water and streams are visual.
    local fountain = Instance.new('Folder',plaza)
    fountain.Name = 'Roost Square Fountain'
    local fx,fz = marker.Position.X,-103
    local cylinderAxis = CFrame.Angles(0,0,math.pi/2)
    local basin = part(fountain,'Stone Basin',Vector3.new(.85,6.6,6.6),
        CFrame.new(fx,.49,fz)*cylinderAxis,{122,128,128},Enum.PartType.Cylinder)
    basin.Material = Enum.Material.Slate
    table.insert(blockers,basin)
    local function roundDetail(name,height,diameter,y,color,material)
        local p = detail(fountain,name,Vector3.new(height,diameter,diameter),fx,y,fz,color,material)
        p.Shape = Enum.PartType.Cylinder
        p.CFrame = p.CFrame*cylinderAxis
        return p
    end
    roundDetail('Limestone Rim',.18,6.8,1.0,limestone,Enum.Material.Limestone)
    local water = roundDetail('Pool Surface',.055,6.13,1.095,{56,120,146},Enum.Material.Glass)
    water.Reflectance = .22
    roundDetail('Bronze Pedestal',1.32,1.15,1.74,{126,98,62},Enum.Material.Metal)
    local cap = roundDetail('Bronze Crown',.28,1.65,2.46,{178,143,84},Enum.Material.Metal)
    for _, axes in {{1,0},{0,1},{-1,0},{0,-1}} do
        local direction = Vector3.new(axes[1],0,axes[2])
        local startPoint = Instance.new('Attachment',cap)
        local endPoint = Instance.new('Attachment',water)
        -- Beam tangents use each attachment's local +X axis.
        local outTangent = (direction+Vector3.new(0,.64,0)).Unit
        local downTangent = (direction-Vector3.new(0,1.65,0)).Unit
        local function tangentFrame(position,tangent)
            local up = (Vector3.yAxis-tangent*tangent.Y).Unit
            return CFrame.fromMatrix(position,tangent,up)
        end
        startPoint.CFrame = cap.CFrame:ToObjectSpace(tangentFrame(cap.Position+direction*.53,outTangent))
        endPoint.CFrame = water.CFrame:ToObjectSpace(tangentFrame(water.Position+direction*2.6+Vector3.new(0,.035,0),downTangent))
        local jet = Instance.new('Beam',cap)
        jet.Name = 'Fountain Jet'
        jet.Attachment0,jet.Attachment1 = startPoint,endPoint
        jet.FaceCamera,jet.Segments,jet.Width0,jet.Width1 = true,10,.12,.06
        jet.CurveSize0,jet.CurveSize1 = .89,1.14
        jet.LightEmission = .3
    end

    for _, tower in {{x=-76,width=17,height=25},{x=-47,width=15,height=19}} do
        local x,w,h = tower.x,tower.width,tower.height
        local core = part(plaza,'Tower Core',Vector3.new(w,h,14),CFrame.new(x,h/2,-105),slate)
        core.Material = concrete
        table.insert(blockers,core)
        detail(plaza,'Roof Cornice',Vector3.new(w+.7,.46,14.65),x,h+.19,-105,slate,Enum.Material.Metal)
        detail(plaza,'Setback Penthouse',Vector3.new(w*.57,2.9,7.2),x,h+1.62,-106,slate,Enum.Material.Metal)
        for y=5,h-1,3 do
            detail(plaza,'Glazed Ribbon',Vector3.new(w-1.1,2.32,.15),x,y,-97.93,glass,Enum.Material.Glass)
            for _, edge in {-1,1} do
                detail(plaza,'Side Glazing',Vector3.new(.16,2.32,12.7),x+edge*(w/2+.055),y,-105,glass,Enum.Material.Glass)
            end
        end
        for dx=-w/2+1.5,w/2-1.4,2.5 do
            detail(plaza,'Curtain-wall Mullion',Vector3.new(.14,h-3,.2),x+dx,h/2+1.45,-97.81,slate,Enum.Material.Metal)
        end
        detail(plaza,'Lobby Canopy',Vector3.new(w*.77,.25,2.2),x,3.65,-97.01,slate,Enum.Material.Metal)
        detail(plaza,'Lobby Light',Vector3.new(w*.69,.06,.15),x,3.51,-96.12,cream,Enum.Material.Neon)
    end
    for _, dx in {-9,9} do
        local x = marker.Position.X+dx
        detail(plaza,'Bench Seat',Vector3.new(3.9,.27,.95),x,.91,-91.65,limestone,concrete)
        local lamp = detail(plaza,'Plaza Lantern',Vector3.new(.47,.52,.47),x,3.2,-92.8,cream,Enum.Material.Neon)
        detail(plaza,'Lantern Post',Vector3.new(.21,3.1,.21),x,1.55,-92.8,slate,Enum.Material.Metal)
        local light = Instance.new('PointLight',lamp)
        light.Color,light.Range,light.Brightness = Color3.fromRGB(255,229,177),9,.45
    end
end

-- The farm is a drive-in landmark, not just a sign on the existing road.
-- The field and dressing never catch a wheel or block a shot; barn/silo do.
local farm = Instance.new('Folder',town)
farm.Name = 'Cluckers Farm'
local wood, metal, grass = Enum.Material.WoodPlanks,Enum.Material.Metal,Enum.Material.Grass
marked(detail(farm,'Cluckers Farm',Vector3.new(51,.07,21),64,.045,-96,{117,139,77},grass),'Farm')
local entrance = detail(farm,'Farm Entrance',Vector3.new(11,.08,14),55,.045,-91.5,{158,129,91},Enum.Material.Ground)
sign(entrance,'Cluckers Farm | Find a flock')
for _, z in {-92,-97,-102} do
    detail(farm,'Field Row',Vector3.new(14,.17,.85),74,.14,z,{110,95,54},Enum.Material.Ground)
    for x = 68,80,2 do
        local sprout = part(farm,'Crop',Vector3.new(.58,.7,.58),CFrame.new(x,.43,z),{158,166,67},Enum.PartType.Ball)
        sprout.Material = grass
        sprout.CanCollide,sprout.CanTouch,sprout.CanQuery = false,false,false
    end
end
local barn = part(farm,'Barn Walls',Vector3.new(17,8,13),CFrame.new(38,4,-102),red)
barn.Material = wood
table.insert(blockers,barn)
-- The imported roof is packaged as static art; only the solid wall blocks the player.
for _, side in {-1,1} do
    local gable = part(farm,'Barn Gable',Vector3.new(13,4.65,8.6),
        CFrame.new(38+4.3*side,10.26,-102)*CFrame.Angles(0,-side*math.pi/2,0),red,nil,'WedgePart')
    gable.Material = wood
    gable.CanCollide,gable.CanTouch,gable.CanQuery = false,false,false
end
detail(farm,'Barn Sliding Door',Vector3.new(6.5,6,.15),38,3,-95.43,{105,53,42},wood)
for _, x in {34.63,41.37} do
    detail(farm,'Barn Door Trim',Vector3.new(.22,6.2,.22),x,3.1,-95.30,cream,wood)
end
local silo = part(farm,'Silo',Vector3.new(12,5.4,5.4),CFrame.new(48.8,6,-105.8)*CFrame.Angles(0,0,math.pi/2),{182,187,177},Enum.PartType.Cylinder)
silo.Material = metal
table.insert(blockers,silo)
local cap = part(farm,'Silo Cap',Vector3.new(5.48,2.4,5.48),CFrame.new(48.8,12,-105.8),{86,96,98},Enum.PartType.Ball)
cap.Material = metal
cap.CanCollide,cap.CanTouch,cap.CanQuery = false,false,false

for _, z in {-64.5,64.5} do
    for x = -11,11,2.2 do
        detail(town,'Crosswalk Stripe',Vector3.new(1.05,.02,2.5),x,.061,z,{226,226,205},concrete)
    end
    for _, x in {-19,19} do
        detail(town,'Streetlight Pole',Vector3.new(.33,9.1,.33),x,4.55,z,{57,63,64},metal)
        local lamp = detail(town,'Streetlight',Vector3.new(2,.22,.75),x-math.sign(x)*.72,9.08,z,{255,224,162},Enum.Material.Neon)
        local light = Instance.new('PointLight',lamp)
        light.Color,light.Range,light.Brightness = Color3.fromRGB(255,216,147),16,.7
    end
end
local function buy(player, price)
    local stats = player:FindFirstChild('leaderstats')
    local cash = stats and stats:FindFirstChild('Cash')
    if not cash or cash.Value < price then return false end
    cash.Value -= price
    return true
end
local sparkleColor = {255,214,105}
local function pickupSparkles(pos)
    local effect = Instance.new('Folder',town)
    effect.Name = 'Golden Crumbs Burst'
    for i=1,6 do
        local angle = i*math.pi/3
        local x,z = pos.X+math.cos(angle)*.99,pos.Z+math.sin(angle)*.99
        detail(effect,'Crumb',Vector3.new(.15,.27,.15),x,pos.Y+.36+(i%2)*.31,z,sparkleColor,Enum.Material.Neon)
    end
    game:GetService('Debris'):AddItem(effect,.36)
end
local function drop(pos, house)
    local owner, coop = house and house.owner, house and house.coop
    local stick = part(town,'Drumstick',Vector3.new(1.27,.84,.92),CFrame.new(pos.X,1,pos.Z),{202,103,40},Enum.PartType.Ball)
    stick.CanCollide,stick.CanTouch,stick.CanQuery = false,false,false
    stick.Material = Enum.Material.SmoothPlastic
    local function bone(name,size,x,z)
        local piece = part(stick,name,size,stick.CFrame*CFrame.new(x,-.09,z),cream,Enum.PartType.Ball)
        piece.CanCollide,piece.CanTouch,piece.CanQuery = false,false,false
    end
    bone('Bone Shank',Vector3.new(.87,.28,.27),.62,0)
    bone('Bone Tip',Vector3.new(.33,.31,.31),1.04,-.11)
    bone('Bone Tip',Vector3.new(.33,.31,.31),1.04,.11)
    local function take(player)
        local stats = player:FindFirstChild('leaderstats')
        if not loot[stick] or not stats or (house and (owner ~= player or house.owner ~= owner or house.coop ~= coop)) then return end
        loot[stick] = nil
        stats.Drumsticks.Value += 1
        if upgrades[player] and upgrades[player].goldenCrumbs then pickupSparkles(stick.Position) end
        stick:Destroy()
    end
    prompt(stick,'Pick up',take)
    stick.ProximityPrompt.RequiresLineOfSight = false
    stick.ProximityPrompt.MaxActivationDistance = 6
    task.delay(30,function()
        if loot[stick] then loot[stick] = nil; stick:Destroy() end
    end)
    loot[stick] = take
end
local function spillCash(victim, pos, armored)
    local stats = victim:FindFirstChild('leaderstats')
    local cash = stats and stats:FindFirstChild('Cash')
    if not cash or cash.Value <= 0 then return end
    local amount = math.max(1, math.floor(cash.Value / (armored and 10 or 5)))
    local bundle = part(town,'Dropped Cash',Vector3.new(1.8,.6,1.4),CFrame.new(pos.X,1,pos.Z),{74,204,104})
    bundle.CanCollide = false
    cash.Value -= amount
    sign(bundle,'Dropped $'..amount)
    local recoverAt = os.clock() + 3
    local function take(player)
        if not loot[bundle] or (player == victim and os.clock() < recoverAt) then return end
        local collector = player:FindFirstChild('leaderstats')
        local balance = collector and collector:FindFirstChild('Cash')
        if not balance then return end
        loot[bundle] = nil
        balance.Value += amount
        bundle:Destroy()
    end
    loot[bundle] = take
    prompt(bundle,'Pick up cash',take)
    task.delay(30,function() loot[bundle] = nil; bundle:Destroy() end)
end
local function chicken(x,z,house)
    local ivory, tan, amber = {255,243,215},{228,204,163},{247,166,64}
    local ground = house and .18 or 0
    local p = part(town,'Chicken',Vector3.new(2.35,1.5,1.72),CFrame.new(x,ground+1.16,z),ivory,Enum.PartType.Ball)
    p.CanCollide, p.CanTouch = false,false
    local pieces = {}
    local function feather(name,size,offset,color,tilt,queryable,side)
        local cf = CFrame.new(offset)*CFrame.Angles(0,0,tilt or 0)
        local visual = part(p,name,size,p.CFrame*cf,color,Enum.PartType.Ball)
        visual.CanCollide, visual.CanTouch, visual.CanQuery = false,false,queryable == true
        table.insert(pieces,{visual=visual, rest=cf, side=side})
    end
    feather('Head',Vector3.new(1,1,.88),Vector3.new(.9,.62,0),ivory,0,true)
    feather('Beak',Vector3.new(.58,.28,.34),Vector3.new(1.46,.53,0),amber,0,true)
    for _, s in {-1,1} do
        feather('Wing',Vector3.new(1.48,.69,.28),Vector3.new(-.15,.03,.79*s),tan,.17,true,s)
        feather('Eye',Vector3.new(.155,.17,.08),Vector3.new(1.04,.76,.42*s),{30,24,20})
        feather('Foot',Vector3.new(.55,.16,.2),Vector3.new(.23,-1.02,.34*s),amber,nil,false,s)
    end
    for i = 0,2 do
        feather('Comb',Vector3.new(.28,.43,.22),Vector3.new(.58+.22*i,1.13-.035*i,0),{220,54,57})
    end
    feather('Tail',Vector3.new(1.05,.43,.55),Vector3.new(-.99,.42,0),tan,-.76,true)
    chickens[p] = {home=p.Position, phase=math.random()*6.28, pieces=pieces, house=house}
    if house then house.bird = p end
end
local function popChicken(p, collector)
    if not p then return end
    local d = chickens[p]
    if not d or (d.house and d.house.owner ~= collector) then return end
    chickens[p] = nil
    local house, coop = d.house, d.house and d.house.coop
    if house then house.bird = nil end
    drop(house and d.home + Vector3.new(1,0,1.4) or p.Position + Vector3.new(0,0,-2), house)
    p:Destroy()
    task.delay(9,function()
        if not house or (house.coop == coop and coop and not house.bird) then
            chicken(d.home.X,d.home.Z,house)
        end
    end)
end
for z=-104,104,13 do
    if math.abs(z)>15 and math.abs(z-48)>12 then chicken(z%3*4-4,z) end
end
for _, spot in {{54,-95},{61,-98},{61,-91}} do
    chicken(spot[1],spot[2])
end
local saleReceipt = Instance.new('RemoteEvent')
saleReceipt.Name = 'CluckersSaleReceipt'
saleReceipt.Parent = game:GetService('ReplicatedStorage')
local function sell(player)
    local stats = player:FindFirstChild('leaderstats')
    if not stats or stats.Drumsticks.Value <= 0 then return end
    local count = stats.Drumsticks.Value
    local paid = count*10
    stats.Cash.Value += paid
    stats.Drumsticks.Value = 0
    player:SetAttribute('Cluckers_FirstDelivery',true)
    saleReceipt:FireClient(player,count,paid)
end
prompt(bay,'Sell drumsticks',sell)
local crumbs = detail(town,'KFS Golden Crumbs',Vector3.new(1.4,.85,1.4),-19.7,1.15,58.2,sparkleColor,Enum.Material.Neon)
detail(town,'Crumbs Display Stand',Vector3.new(.9,.95,.9),-19.7,.48,58.2,red,concrete)
sign(crumbs,'Golden Crumbs  |  $25 once per session')
prompt(crumbs,'Toggle pickup sparkle',function(player)
    local u = upgrades[player]
    if not u then return end
    if not u.ownsGoldenCrumbs then
        if not buy(player,25) then return end
        u.ownsGoldenCrumbs = true
    end
    u.goldenCrumbs = not u.goldenCrumbs
    player:SetAttribute('Cluckers_GoldenCrumbs',u.goldenCrumbs)
end)
crumbs.ProximityPrompt.MaxActivationDistance = 5
crumbs.ProximityPrompt.RequiresLineOfSight = false
-- A roadside workshop with an open forecourt. Keep every decorative piece
-- inert: only the workshop shell should stop a car or block a plunger ray.
local garage = Instance.new('Folder',town)
garage.Name = 'Roost Motor Works'
marked(detail(garage,'Garage',Vector3.new(15,.08,28),24.75,.023,5,
    {118,126,124},concrete),'Garage')
local garageWall = part(garage,'Workshop Shell',Vector3.new(11,7,27),CFrame.new(37.7,3.5,5),{78,98,107})
garageWall.Material = Enum.Material.Brick
table.insert(blockers,garageWall)
local teal, graphite = {25,114,115},{52,61,63}
-- The standing-seam roof is an inert static mesh packaged with the landmarks.
detail(garage,'Drive-up Canopy',Vector3.new(4.4,.28,27.3),30.2,6.07,5,teal,metal)
for _, z in {-3,5,13} do
    detail(garage,'Bay Frame',Vector3.new(.18,5.05,6.3),32.12,2.52,z,graphite,metal)
    detail(garage,'Roll-up Door',Vector3.new(.16,4.5,5.7),31.99,2.48,z,{106,131,136},metal)
    for y = .75,4.25,.5 do
        detail(garage,'Door Seam',Vector3.new(.09,.04,5.52),31.88,y,z,{73,94,98},metal)
    end
    local strip = detail(garage,'Bay Light',Vector3.new(1.65,.09,.38),30.9,5.88,z,{255,232,168},Enum.Material.Neon)
    local glow = Instance.new('PointLight',strip)
    glow.Color,glow.Brightness,glow.Range = Color3.fromRGB(255,217,157),.45,10
    detail(garage,'Bay Divider',Vector3.new(8,.025,.18),27,.082,z-3.6,stripe,concrete)
end
detail(garage,'Bay Divider',Vector3.new(8,.025,.18),27,.082,16.6,stripe,concrete)
local garageSign = detail(garage,'Workshop Sign',Vector3.new(.17,1.3,13),31.89,6.28,5,teal,metal)
local garageFront = Instance.new('SurfaceGui',garageSign)
garageFront.Face,garageFront.CanvasSize = Enum.NormalId.Left,Vector2.new(490,64)
local garageTitle = Instance.new('TextLabel',garageFront)
garageTitle.Size,garageTitle.BackgroundTransparency = UDim2.fromScale(1,1),1
garageTitle.Text,garageTitle.TextColor3 = 'ROOST MOTOR WORKS',Color3.fromRGB(251,235,194)
garageTitle.Font,garageTitle.TextScaled = Enum.Font.GothamBold,true
local function upgradePrompt(name, key, price, x, z)
    local station = detail(garage,name,Vector3.new(2.4,.36,2.4),x,.21,z,teal,metal)
    sign(station,name..'  $'..price)
    prompt(station, 'Buy $'..price, function(player)
        local u = upgrades[player]
        if u and not u[key] and buy(player,price) then
            u[key] = true
            player:SetAttribute('Cluckers_'..key,true)
        end
    end)
end
upgradePrompt('Speed','speed',30,23,-3)
upgradePrompt('Armor','armor',40,23,5)
upgradePrompt('Roof Plunger','roof',60,23,13)

-- Paint is a session unlock. Only the owner's exterior panels change; the
-- collision envelope, seats, and handling never depend on the paint color.
local paints = {
    {'Roost Teal',{31,139,151},0},
    {'Sunset Copper',{188,87,52},20},
    {'Orchard Plum',{117,79,150},20},
}
for i, style in paints do
    local x,z = 27.6, 1+(i-1)*8
    local swatch = detail(garage,style[1],Vector3.new(1.75,1.08,1.75),x,.6,z,style[2],metal)
    detail(garage,'Paint Stand',Vector3.new(.67,.64,.67),x,.33,z,graphite,metal)
    sign(swatch,style[1]..(style[3]>0 and (' | $'..style[3]..' once') or ' | Free'))
    prompt(swatch,'Select paint',function(player)
        local u = upgrades[player]
        if not u then return end
        if style[3]>0 and not (u.paints and u.paints[i]) then
            if not buy(player,style[3]) then return end
            u.paints = u.paints or {}
            u.paints[i] = true
        end
        u.paint = i
        local car = cars[player]
        if car then
            local color = Color3.fromRGB(table.unpack(style[2]))
            for _, panel in car.paintPanels do panel.Color = color end
        end
    end)
    swatch.ProximityPrompt.MaxActivationDistance = 5
    swatch.ProximityPrompt.RequiresLineOfSight = false
end

-- Roadside savings bank. The open lane fits the rally car and only the
-- building shell participates in physics. Saved cash lasts for this session.
do
    local bank = Instance.new('Folder',town)
    bank.Name = 'Roost Savings'
    local charcoal, brass, limestone = {44,57,60},{171,132,70},{206,193,163}
    local darkGlass = {55,91,97}
    local shell = part(bank,'Bank Shell',Vector3.new(16,8.5,20),CFrame.new(-35.5,4.25,16),limestone)
    shell.Material = Enum.Material.Limestone
    table.insert(blockers,shell)
    local lane = marked(detail(bank,'Savings Drive-through',Vector3.new(10,.09,30),-21.6,.145,16,charcoal,asphalt),'Bank')
    for _, z in {4.1,27.9} do
        detail(bank,'Driveway Apron',Vector3.new(9,.09,7.5),-18.5,.14,z,charcoal,asphalt)
    end
    for _, x in {-25.8,-17.4} do
        detail(bank,'Lane Stripe',Vector3.new(.16,.025,19),x,.205,16,cream,concrete)
    end
    -- The copper roof is a static imported landmark; the limestone shell stays solid.
    detail(bank,'Glass Transom',Vector3.new(.19,1.36,17.8),-27.43,6.88,16,darkGlass,Enum.Material.Glass)
    for z=8,24,4 do
        detail(bank,'Brass Mullion',Vector3.new(.16,1.43,.115),-27.30,6.88,z,brass,metal)
    end
    detail(bank,'Teller Canopy',Vector3.new(5.15,.32,20.4),-25.02,5.95,16,charcoal,metal)
    local fascia = detail(bank,'Bank Sign',Vector3.new(.18,.92,16),-22.39,6.25,16,charcoal,metal)
    local gui = Instance.new('SurfaceGui',fascia)
    gui.Face,gui.CanvasSize = Enum.NormalId.Right,Vector2.new(540,52)
    local name = Instance.new('TextLabel',gui)
    name.Size,name.BackgroundTransparency = UDim2.fromScale(1,1),1
    name.Text,name.Font,name.TextScaled = 'ROOST SAVINGS  |  DRIVE-THROUGH',Enum.Font.GothamBold,true
    name.TextColor3 = Color3.fromRGB(table.unpack(cream))
    local transactionLimit, promptRadius = 25,6.5
    for index, depositing in {true,false} do
        local z = index==1 and 11 or 21
        detail(bank,'Teller Window',Vector3.new(.21,2.16,3.5),-27.38,3.63,z,darkGlass,Enum.Material.Glass)
        detail(bank,'Brass Sill',Vector3.new(.58,.16,3.8),-27.31,2.52,z,brass,metal)
        local action = depositing and 'SAVE CASH' or 'WITHDRAW CASH'
        local plaque = detail(bank,action..' Plaque',Vector3.new(.14,.52,3.65),-27.26,5.15,z,
            depositing and {37,86,74} or {47,70,101},metal)
        local plaqueGui = Instance.new('SurfaceGui',plaque)
        plaqueGui.Face,plaqueGui.CanvasSize = Enum.NormalId.Right,Vector2.new(320,46)
        local plaqueText = Instance.new('TextLabel',plaqueGui)
        plaqueText.Size,plaqueText.BackgroundTransparency = UDim2.fromScale(1,1),1
        plaqueText.Text,plaqueText.Font,plaqueText.TextScaled = action,Enum.Font.GothamBold,true
        plaqueText.TextColor3 = Color3.fromRGB(table.unpack(cream))
        local light = detail(bank,'Teller Lamp',Vector3.new(1.25,.1,.65),-24.85,5.73,z,cream,Enum.Material.Neon)
        local glow = Instance.new('PointLight',light)
        glow.Color,glow.Range,glow.Brightness = Color3.fromRGB(255,227,177),9,.42
        local kiosk = detail(bank,depositing and 'Deposit Teller' or 'Withdrawal Teller',
            Vector3.new(.62,.85,1.25),lane.Position.X-4.55,2.4,z,brass,metal)
        prompt(kiosk,depositing and 'Save up to $25' or 'Withdraw up to $25',function(player)
            local character = player.Character
            local root = character and character:FindFirstChild('HumanoidRootPart')
            local hum = character and character:FindFirstChildOfClass('Humanoid')
            if not root or not hum or hum.Health <= 0 or (root.Position-kiosk.Position).Magnitude > promptRadius then return end
            local stats = player:FindFirstChild('leaderstats')
            local cash = stats and stats:FindFirstChild('Cash')
            if not cash or not upgrades[player] then return end
            local saved = player:GetAttribute('Cluckers_Savings') or 0
            local amount = math.min(transactionLimit,depositing and cash.Value or saved)
            if amount <= 0 then return end
            local transfer = depositing and amount or -amount
            cash.Value -= transfer
            player:SetAttribute('Cluckers_Savings',saved+transfer)
        end)
        kiosk.ProximityPrompt.MaxActivationDistance = promptRadius
        kiosk.ProximityPrompt.RequiresLineOfSight = false
    end
end

-- Walk-in cottages: leave a real doorway and give the cash purchases an interior.
local houseColors = {{181,127,102},{211,177,123},{145,167,148},{150,162,183}}
local decorThemes = {
    {'Farmhouse',{96,130,132},{137,87,64},{222,191,137},{248,225,166}},
    {'Canalside',{48,109,136},{58,77,90},{137,201,204},{243,239,209}},
    {'Sunset',{163,76,79},{101,57,80},{243,146,115},{254,207,139}},
}
local furnishAction, furnishingName = 'Furnish for $25', 'Furnishing Spot'
for i, spot in {{-48,-48},{-48,48},{48,-48},{48,48}} do
    local x,z = spot[1],spot[2]
    local plot = Instance.new('Folder', town)
    plot.Name = 'House '..i
    local function wall(name,size,dx,y,dz)
        local p = part(plot,name,size,CFrame.new(x+dx,y,z+dz),houseColors[i])
        p.Material = Enum.Material.Brick
        table.insert(blockers,p)
    end
    wall('Back Wall',Vector3.new(16,7,.42),0,3.5,-6)
    for _, side in {-1,1} do
        wall('Side Wall',Vector3.new(.42,7,12),side*7.8,3.5,0)
        wall('Front Wall',Vector3.new(5.6,7,.42),side*5.2,3.5,6)
        -- Cottage roofs are static visual meshes packaged with the landmarks.
        local paneX = x+side*5.1
        detail(plot,'Window Frame',Vector3.new(3.3,2.65,.14),paneX,4.2,z+6.24,cream,wood)
        detail(plot,'Window Glass',Vector3.new(2.98,2.33,.14),paneX,4.2,z+6.32,{98,151,166},Enum.Material.Glass)
        detail(plot,'Window Mullion',Vector3.new(.11,2.4,.15),paneX,4.2,z+6.40,cream,wood)
        detail(plot,'Window Sill',Vector3.new(3.5,.16,.51),paneX,2.88,z+6.38,cream,wood)
        for j=1,7 do
            detail(plot,'Gable Siding',Vector3.new(.38,.52,11.7-(j-1)*1.55),
                x+side*7.8,6.97+j*.5,z,houseColors[i],wood)
        end
    end
    wall('Door Lintel',Vector3.new(4.8,1.6,.42),0,6.2,6)
    local floor = part(plot,'Cottage Floor',Vector3.new(15.6,.2,11.6),CFrame.new(x,.08,z),cream)
    floor.Material = wood
    detail(plot,'Porch',Vector3.new(6.5,.16,2.45),x,.075,z+7.4,{133,113,94},concrete)
    for _, dx in {-2.29,2.29} do
        detail(plot,'Door Casing',Vector3.new(.23,5.35,.24),x+dx,2.68,z+6.29,cream,wood)
    end
    local lamp = detail(plot,'Porch Lantern',Vector3.new(.37,.64,.34),x+2.85,4.95,z+6.37,cream,Enum.Material.Neon)
    local glow = Instance.new('PointLight',lamp)
    glow.Color,glow.Range,glow.Brightness = Color3.fromRGB(255,219,159),9,.42
    local claim = marked(detail(plot,'House '..i,Vector3.new(3,.08,2.6),x,.06,z+9.5,{39,121,114},concrete),'Home')
    local decor = detail(plot,'Furnishing Spot',Vector3.new(2.6,.07,2.6),x+4,.23,z+1.6,{114,85,147},wood)
    local coop = detail(plot,'Indoor Coop',Vector3.new(2.6,.07,2.6),x-4,.23,z+1.6,{150,94,49},wood)
    local h = {plot=plot,claim=claim,decorSpot=decor,coopSpot=coop}
    prompt(claim,'Claim for $50',function(player)
        if h.owner or houseFor[player] or not buy(player,50) then return end
        h.owner, houseFor[player] = player,h
        plot:SetAttribute('Owner',player.Name)
        claim.Color = Color3.fromRGB(231,182,68)
        claim.ProximityPrompt.Enabled = false
        decor.ProximityPrompt.Enabled,coop.ProximityPrompt.Enabled = true,true
    end)
    prompt(decor,furnishAction,function(player)
        if h.owner ~= player then return end
        if not h.decor then
            if not buy(player,25) then return end
            local set = Instance.new('Folder',plot)
            set.Name,h.decor,h.theme = 'Furnished Interior',set,0
            detail(set,'Woven Rug',Vector3.new(4.5,.04,4.2),x+4,.215,z+.8,cream,Enum.Material.Fabric)
            detail(set,'Bench Seat',Vector3.new(4.1,.45,1.4),x+4,1.18,z-3.85,cream,wood)
            detail(set,'Bench Back',Vector3.new(4.1,1.25,.2),x+4,1.92,z-4.45,cream,wood)
            detail(set,'Bench Cushion',Vector3.new(3.93,.23,1.23),x+4,1.47,z-3.81,cream,Enum.Material.Fabric)
            for _, dx in {2.3,5.7} do
                detail(set,'Bench Leg',Vector3.new(.28,1.0,1.15),x+dx,.65,z-3.85,{102,76,59},wood)
                local pillow = part(set,'Throw Pillow',Vector3.new(.73,.73,.26),
                    CFrame.new(x+dx,1.87,z-4.16)*CFrame.Angles(-.14,0,(dx-4)*.14),cream)
                pillow.CanCollide,pillow.CanTouch,pillow.CanQuery = false,false,false
                pillow.Material = Enum.Material.Fabric
            end
        end
        h.theme = h.theme % #decorThemes + 1
        local name,rug,frame,cushion,pillow = table.unpack(decorThemes[h.theme])
        local colors = {['Woven Rug']=rug,['Bench Seat']=frame,['Bench Back']=frame,
            ['Bench Leg']=frame,['Bench Cushion']=cushion,['Throw Pillow']=pillow}
        for _, piece in h.decor:GetChildren() do
            piece.Color = Color3.fromRGB(table.unpack(colors[piece.Name]))
        end
        plot:SetAttribute('DecorTheme',name)
        decor.Color = Color3.fromRGB(table.unpack(rug))
        decor.ProximityPrompt.ActionText,decor.ProximityPrompt.ObjectText = 'Change style (free)',name
    end)
    prompt(coop,'Build indoor coop for $45',function(player)
        if h.owner ~= player or h.coop or not buy(player,45) then return end
        local set = Instance.new('Folder',plot)
        set.Name,h.coop = 'Nesting Coop',set
        detail(set,'Straw Bedding',Vector3.new(4.8,.18,3.15),x-4.65,.3,z-3.75,{197,161,87},Enum.Material.Fabric)
        detail(set,'Nest Back',Vector3.new(4.9,2,.19),x-4.65,1.22,z-5.24,{146,89,57},wood)
        for _, dx in {-7.05,-4.65,-2.25} do
            detail(set,'Nest Divider',Vector3.new(.2,1.5,2.8),x+dx,1,z-3.85,cream,wood)
        end
        detail(set,'Nest Shelf',Vector3.new(4.95,.18,2.96),x-4.65,2.17,z-3.82,{146,89,57},wood)
        local perch = detail(set,'Toy Plunger Station',Vector3.new(.9,1.05,.9),x-4,.71,z-.3,{110,65,53},wood)
        prompt(perch,'Pop coop chicken',function(p)
            if h.owner == p and h.coop == set then popChicken(h.bird,p) end
        end)
        perch.ProximityPrompt.MaxActivationDistance = 5
        -- Let the bird patrol the aisle, not the furniture or nesting shelf.
        chicken(x-3.5,z+2.35,h)
        coop.ProximityPrompt.Enabled = false
    end)
    decor.ProximityPrompt.Enabled,coop.ProximityPrompt.Enabled = false,false
end
local pad = marked(part(town,'Car Pickup',Vector3.new(6,1,6),CFrame.new(-10,.5,0),{28,133,124}),'Car')
sign(pad,'Get a car | Move to drive')
local replicated = game:GetService('ReplicatedStorage')
mapData.Parent = replicated
local drive = Instance.new('RemoteEvent',replicated)
drive.Name = 'CluckersDrive'
local fire = Instance.new('RemoteEvent',replicated)
fire.Name = 'CluckersFire'
local parkedRed = Color3.fromRGB(92,25,29)
local runningRed = Color3.fromRGB(177,41,46)
local brakeRed = Color3.fromRGB(255,49,36)
local function showCarLights(car, occupied, braking, reversing)
    local mode = not occupied and 'parked' or (braking and 'brake' or (reversing and 'reverse' or 'drive'))
    if car.lightMode == mode then return end
    car.lightMode = mode
    for _, lamps in car.lamps do
        lamps.beam.Enabled = occupied
        lamps.head.Material = occupied and Enum.Material.Neon or Enum.Material.Glass
        lamps.tail.Material = occupied and Enum.Material.Neon or Enum.Material.Glass
        lamps.tail.Color = mode == 'brake' and brakeRed or (occupied and runningRed or parkedRed)
        lamps.reverse.Material = mode == 'reverse' and Enum.Material.Neon or Enum.Material.Glass
    end
end
local boardingSpeed = 1
local function canRide(car, owner)
    local driver = car.seat.Occupant
    return driver and driver.Parent == owner.Character and driver.Health > 0
        and not car.passenger.Occupant and math.abs(car.speed) <= boardingSpeed
end
local function updateBoarding(car, owner)
    local driverFree = car.seat.Occupant == nil
    local gunnerFree = not not canRide(car,owner)
    if car.driverPrompt.Enabled ~= driverFree then car.driverPrompt.Enabled = driverFree end
    if car.gunnerPrompt.Enabled ~= gunnerFree then car.gunnerPrompt.Enabled = gunnerFree end
end
prompt(pad,'Get car',function(player)
    local humanoid = player.Character and player.Character:FindFirstChildOfClass('Humanoid')
    if not humanoid or humanoid.Health <= 0 or humanoid.SeatPart then return end
    local prior = cars[player]
    if prior and prior.passenger.Occupant then return end
    local cf
    for _, z in {-9, -20, -31, 10, 21, 32} do
        for _, x in {4, -5} do
            local candidate = CFrame.new(x, 1.5, z)
            local clear = true
            for owner, car in cars do
                if owner ~= player and (car.model:GetPivot().Position - candidate.Position).Magnitude < 11 then
                    clear = false
                    break
                end
            end
            if clear then cf = candidate; break end
        end
        if cf then break end
    end
    if not cf then return end
    if cars[player] then cars[player].model:Destroy() end
    local model = Instance.new('Model',town)
    model.Name = player.Name..' Car'
    local paint = paints[(upgrades[player] or {}).paint or 1][2]
    local paintPanels = {}
    local dark, rim = {31,36,42},{191,204,210}
    local body = part(model,'Chassis',Vector3.new(5,1.4,8),cf,paints[1][2])
    body.Transparency = 1 -- sole gameplay collision/query envelope
    model.PrimaryPart = body
    local function trim(name,size,localCF,color,material,shape)
        local p = part(model,name,size,cf*localCF,color,shape)
        p.Material = material
        p.CanCollide, p.CanTouch, p.CanQuery = false,false,false
        return p
    end
    local function solid(name,size,x,y,z,color,material,shape)
        return trim(name,size,CFrame.new(x,y,z),color,material,shape)
    end
    local metal, glass, rubber = Enum.Material.Metal, Enum.Material.Glass, Enum.Material.Rubber
    local cylinder = Enum.PartType.Cylinder
    local shell = rallyShell:Clone()
    shell.CFrame, shell.Color = cf*CFrame.new(0,-.035,-.01),Color3.fromRGB(table.unpack(paint))
    shell.Parent = model
    table.insert(paintPanels,shell)
    for _, signZ in {-1,1} do
        solid('Bumper',Vector3.new(4.4,.38,.21),0,-.39,signZ*3.83,dark,rubber)
    end
    table.insert(paintPanels,solid('Painted roof',Vector3.new(3.73,.22,2.15),0,1.5,.27,paint,metal))
    for _, signZ in {-1,1} do
        local p = trim('Sloped glazing',Vector3.new(3.65,.082,1.43),CFrame.new(0,.96,.3+signZ*1.49)*CFrame.Angles(signZ*.69,0,0),{66,117,135},glass)
        p.Transparency, p.Reflectance = .27,.12
    end
    local lamps = {}
    for _,x in {-1,1} do
        local pane = solid('Side glass',Vector3.new(.08,.61,2.08),1.78*x,1.075,.28,{66,117,135},glass)
        pane.Transparency, pane.Reflectance = .39,.12
        solid('Side mirror',Vector3.new(.42,.23,.31),2.02*x,1.04,-.87,dark,metal)
        solid('Door sill',Vector3.new(.12,.28,3.02),2.36*x,-.3,.12,dark,metal)
        local head = solid('Headlamp',Vector3.new(.91,.31,.13),1.46*x,-.08,-3.86,{252,238,182},glass)
        local tail = solid('Tail lamp',Vector3.new(.7,.26,.13),1.54*x,-.08,3.86,{92,25,29},glass)
        local reverse = solid('Reverse lens',Vector3.new(.24,.22,.13),1.02*x,-.08,3.86,{236,235,213},glass)
        local beam = Instance.new('SpotLight',head)
        beam.Face, beam.Range, beam.Angle = Enum.NormalId.Front,30,58
        beam.Color, beam.Brightness, beam.Enabled = Color3.fromRGB(255,234,194),1.25,false
        table.insert(lamps,{head=head,tail=tail,reverse=reverse,beam=beam})
        for _,z in {-2.6,2.6} do
            solid('Tire',Vector3.new(.8,1.8,1.8),2.27*x,-.41,z,dark,rubber,cylinder)
            solid('Wheel rim',Vector3.new(.09,1.16,1.16),2.69*x,-.41,z,rim,metal,cylinder)
            solid('Hub',Vector3.new(.11,.45,.45),2.74*x,-.41,z,dark,metal,cylinder)
        end
    end
    solid('Grille',Vector3.new(1.49,.24,.12),0,-.09,-3.84,dark,metal)
    solid('Plate',Vector3.new(.82,.27,.09),0,-.12,3.86,{224,227,215},metal)
    local seat = Instance.new('Seat',model)
    seat.Name = 'Driver Seat'
    seat.Anchored, seat.Transparency, seat.CanCollide, seat.CanTouch, seat.CanQuery = true,1,false,false,false
    seat.CFrame = cf*CFrame.new(-1.05,1.5,.55)
    seat:SetAttribute('CluckersSeat','Driver')
    local passenger = Instance.new('Seat',model)
    passenger.Name = 'Gunner Seat'
    passenger.Anchored, passenger.Transparency, passenger.CanCollide, passenger.CanTouch, passenger.CanQuery = true,1,false,false,false
    passenger.CFrame = cf*CFrame.new(1.05,1.5,.55)
    passenger:SetAttribute('CluckersSeat','Gunner')
    local turret = part(model,'Toy Plunger Mount',Vector3.new(2.5,.55,.55),cf*CFrame.new(0,1.97,-1.6),{192,70,57},Enum.PartType.Cylinder)
    turret.CanCollide = false
    turret.CFrame *= CFrame.Angles(0,math.pi/2,0)
    local car = {model=model,seat=seat,passenger=passenger,turret=turret,paintPanels=paintPanels,lamps=lamps,speed=0,throttle=0,turn=0,last=0}
    cars[player] = car
    local function freeHumanoid(rider)
        local h = rider.Character and rider.Character:FindFirstChildOfClass('Humanoid')
        if h and h.Health > 0 and not h.SeatPart then return h end
    end
    car.driverPrompt = prompt(seat,'Get back in',function(rider)
        if cars[player] ~= car or rider ~= player or seat.Occupant then return end
        local h = freeHumanoid(rider)
        if h then seat:Sit(h) end
    end)
    car.gunnerPrompt = prompt(passenger,'Ride shotgun',function(rider)
        if cars[player] ~= car or rider == player or not canRide(car,player) then return end
        local h = freeHumanoid(rider)
        if h then passenger:Sit(h) end
    end)
    for _, q in {car.driverPrompt,car.gunnerPrompt} do
        q.MaxActivationDistance, q.RequiresLineOfSight = 7,false
    end
    car.gunnerPrompt.Enabled = false
    passenger:GetPropertyChangedSignal('Occupant'):Connect(function()
        if cars[player] == car then updateBoarding(car,player) end
    end)
    seat:GetPropertyChangedSignal('Occupant'):Connect(function()
        if cars[player] ~= car then return end
        car.speed, car.throttle, car.turn, car.last = 0, 0, 0, 0
        local occupant = seat.Occupant
        if occupant and occupant.Parent ~= player.Character then
            local weld = seat:FindFirstChild('SeatWeld')
            if weld then weld:Destroy() end
            occupant.Sit = false
        end
        updateBoarding(car,player)
    end)
    seat:Sit(humanoid)
    updateBoarding(car,player)
end)
local function validDriveAxis(value)
    -- The positive range check rejects NaN and infinity as well as out-of-range input.
    return type(value) == 'number' and value >= -1 and value <= 1
end
drive.OnServerEvent:Connect(function(player, throttle, turn)
    local c = cars[player]
    if not c or not c.seat.Occupant or c.seat.Occupant.Parent ~= player.Character then return end
    if not (validDriveAxis(throttle) and validDriveAxis(turn)) then return end
    c.throttle,c.turn,c.last = throttle,turn,os.clock()
end)
fire.OnServerEvent:Connect(function(player, target)
    if typeof(target) ~= 'Vector3' then return end
    local char = player.Character
    local hum = char and char:FindFirstChildOfClass('Humanoid')
    if not hum or hum.Health <= 0 or not hum.SeatPart then return end
    local car, delay
    for owner, c in cars do
        if hum.SeatPart == c.passenger and c.passenger.Occupant == hum then
            car, delay = c,.65
            break
        elseif owner == player and hum.SeatPart == c.seat and c.seat.Occupant == hum and upgrades[player] and upgrades[player].roof then
            car, delay = c,1.2
            break
        end
    end
    if not car then return end
    local now = os.clock()
    if now < (lastShot[player] or 0) then return end
    local origin = car.turret.Position + Vector3.new(0,.55,0)
    local delta = target-origin
    local mag = delta.Magnitude
    if not (mag > .1 and mag < 1e5) then return end
    lastShot[player] = now + delay
    local exclude = {car.model,char}
    local other = car.seat.Occupant == hum and car.passenger.Occupant or car.seat.Occupant
    if other then table.insert(exclude,other.Parent) end
    local params = RaycastParams.new()
    params.FilterType, params.FilterDescendantsInstances = Enum.RaycastFilterType.Exclude,exclude
    local result = workspace:Raycast(origin,delta.Unit*math.min(mag,90),params)
    local finish = result and result.Position or origin + delta.Unit*math.min(mag,90)
    local length = (finish-origin).Magnitude
    if length > .05 then
        local tracer = part(town,'Toy Plunger Trail',Vector3.new(.12,.12,length),CFrame.lookAt((origin+finish)*.5,finish),{255,127,86})
        tracer.Material, tracer.CanCollide, tracer.CanTouch, tracer.CanQuery = Enum.Material.Neon,false,false,false
        game:GetService('Debris'):AddItem(tracer,.13)
    end
    if not result then return end
    local hit = result.Instance
    if chickens[hit] then popChicken(hit,player); return end
    if chickens[hit.Parent] then popChicken(hit.Parent,player); return end
    for victim, c in cars do
        if c ~= car and hit:IsDescendantOf(c.model) then
            local driver = c.seat.Occupant
            if driver and driver.Parent == victim.Character and now >= (c.nextSpill or 0) then
                c.nextSpill = now + 3
                spillCash(victim,finish,upgrades[victim] and upgrades[victim].armor)
            end
            return
        end
    end
    local model = hit:FindFirstAncestorOfClass('Model')
    local victim = model and Players:GetPlayerFromCharacter(model)
    if victim and victim ~= player and victim:GetAttribute('CluckersSpillUntil') == nil then
        victim:SetAttribute('CluckersSpillUntil',true)
        spillCash(victim,finish,false)
        task.delay(3,function() if victim.Parent then victim:SetAttribute('CluckersSpillUntil',nil) end end)
    end
end)
local function addPlayer(player)
    if upgrades[player] then return end
    upgrades[player] = {}
    local stats = Instance.new('Folder',player)
    stats.Name = 'leaderstats'
    for _, name in {'Cash','Drumsticks'} do Instance.new('IntValue',stats).Name = name end
end
Players.PlayerAdded:Connect(addPlayer)
for _, player in Players:GetPlayers() do addPlayer(player) end
Players.PlayerRemoving:Connect(function(player)
    if cars[player] then cars[player].model:Destroy(); cars[player] = nil end
    upgrades[player],lastShot[player] = nil,nil
    local h = houseFor[player]
    if not h then return end
    houseFor[player],h.owner = nil,nil
    h.plot:SetAttribute('Owner',nil)
    h.plot:SetAttribute('DecorTheme',nil)
    h.claim.Color = Color3.fromRGB(39,121,114)
    h.claim.ProximityPrompt.Enabled = true
    h.decorSpot.Color = Color3.fromRGB(114,85,147)
    local decorPrompt = h.decorSpot.ProximityPrompt
    decorPrompt.Enabled,h.coopSpot.ProximityPrompt.Enabled = false,false
    decorPrompt.ActionText,decorPrompt.ObjectText = furnishAction,furnishingName
    if h.decor then h.decor:Destroy(); h.decor,h.theme = nil,nil end
    if h.coop then h.coop:Destroy(); h.coop = nil end
    if h.bird then
        chickens[h.bird] = nil
        h.bird:Destroy()
        h.bird = nil
    end
end)
local tickTime = 0
RunService.Heartbeat:Connect(function(dt)
    tickTime += dt
    if tickTime<.04 then return end
    dt = math.min(tickTime,.1)
    tickTime = 0
    local now = os.clock()
    for p, d in chickens do
        local phase = now*1.15+d.phase
        local drift = now*.72+d.phase
        local roamX, roamZ = 3,2
        if d.house then roamX,roamZ = .9,.55 end
        local vx,vz = math.cos(phase)*1.15*roamX,-math.sin(drift)*.72*roamZ
        if vx*vx+vz*vz > .0144 then d.yaw = math.atan2(-vz,vx) end
        local gait = now*(d.house and 7 or 10)+d.phase
        local stride = math.sin(gait)
        local bob = .037*(1-math.cos(gait*2))
        local step = Vector3.new(math.sin(phase)*roamX,bob,math.cos(drift)*roamZ)
        p.CFrame = CFrame.new(d.home+step)*CFrame.Angles(0,d.yaw or 0,0)
        for _, piece in d.pieces do
            local rest, visual = piece.rest, piece.visual
            if visual.Name == 'Foot' then
                local beat = stride*piece.side
                -- Cancel the body bob at the planted foot; lift only the swing foot.
                visual.CFrame = p.CFrame*CFrame.new(beat*.27,math.max(beat,0)*.15-bob,0)*rest
            elseif visual.Name == 'Wing' then
                visual.CFrame = p.CFrame*rest*CFrame.Angles(piece.side*(.15+.12*math.cos(gait*2)),0,0)
            elseif visual.Name == 'Head' or visual.Name == 'Eye' or visual.Name == 'Beak' or visual.Name == 'Comb' then
                visual.CFrame = p.CFrame*CFrame.new(.086*math.cos(gait),0,0)*rest
            else
                visual.CFrame = p.CFrame*rest
            end
        end
    end
    for player,c in cars do
        if c.seat.Occupant and c.seat.Occupant.Parent == player.Character then
            local active = now-c.last<.45
            local target = (active and c.throttle or 0)*(upgrades[player] and upgrades[player].speed and 36 or 24)
            local priorSpeed = c.speed
            c.speed += math.clamp(target-c.speed,-48*dt,48*dt)
            local steer = active and c.turn or 0
            local cf = c.model:GetPivot()*CFrame.Angles(0,-steer*math.clamp(c.speed/8,-1,1)*1.8*dt,0)*CFrame.new(0,0,-c.speed*dt)
            local chassis = c.model.PrimaryPart
            local otherChassis, owners = table.clone(blockers), {}
            for owner, other in cars do
                if owner ~= player then
                    local targetPart = other.model.PrimaryPart
                    table.insert(otherChassis, targetPart)
                    owners[targetPart] = owner
                end
            end
            local blocked = math.abs(cf.X)>=113 or math.abs(cf.Z)>=113
            if not blocked and #otherChassis > 0 then
                local overlap = OverlapParams.new()
                overlap.FilterType = Enum.RaycastFilterType.Include
                overlap.FilterDescendantsInstances = otherChassis
                overlap.MaxParts = 1
                local hit = workspace:GetPartBoundsInBox(cf, chassis.Size - Vector3.new(.2, 0, .2), overlap)[1]
                blocked = hit ~= nil
                if hit and owners[hit] and math.abs(c.speed) >= 12 then
                    local victim = owners[hit]
                    local other = cars[victim]
                    local occupant = other.seat.Occupant
                    if occupant and occupant.Parent == victim.Character and now >= (other.nextSpill or 0) then
                        other.nextSpill = now + 5
                        local cash = victim.leaderstats.Cash
                        local divisor = upgrades[victim] and upgrades[victim].armor and 10 or 5
                        if cash.Value > 0 then cash.Value -= math.max(1,math.floor(cash.Value/divisor)) end
                    end
                end
            end
            if blocked then c.speed = 0 else c.model:PivotTo(cf) end
            local slowing = math.abs(priorSpeed) > 2 and (c.speed*priorSpeed <= 0
                or math.abs(priorSpeed)-math.abs(c.speed) > .1)
            showCarLights(c,true,slowing,c.speed < -1)
            local pos = c.model:GetPivot().Position
            if math.abs(c.speed)>5 then
                for p,d in chickens do
                    if (p.Position-pos).Magnitude<4.5 then
                        popChicken(p,player)
                    end
                end
            end
            for p,take in loot do if (p.Position-pos).Magnitude<5 then take(player) end end
            if math.abs(pos.X)<8 and math.abs(pos.Z-48)<7 then sell(player) end
        else
            c.speed,c.last = 0,0
            showCarLights(c,false,false,false)
        end
        updateBoarding(c,player)
    end
end)
