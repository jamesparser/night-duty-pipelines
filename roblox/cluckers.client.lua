local player = game:GetService('Players').LocalPlayer
local replicated = game:GetService('ReplicatedStorage')
local drive = replicated:WaitForChild('CluckersDrive')
local fire = replicated:WaitForChild('CluckersFire')
local actions = game:GetService('ContextActionService')
local input = game:GetService('UserInputService')
local gui = Instance.new('ScreenGui',player:WaitForChild('PlayerGui'))
gui.Name, gui.ResetOnSpawn = 'CluckersHud',false
local hint = Instance.new('TextLabel',gui)
hint.Name = 'DrivingHint'
hint.AnchorPoint = Vector2.new(.5,1)
hint.Text = ''
hint.Position, hint.Size = UDim2.new(.5,0,1,-32),UDim2.new(.9,0,0,40)
hint.BackgroundColor3, hint.BackgroundTransparency = Color3.fromRGB(21,31,38),.22
hint.TextColor3, hint.TextScaled = Color3.fromRGB(255,241,207),true
hint.Font = Enum.Font.GothamBold
Instance.new('UICorner',hint)
local clamp = Instance.new('UITextSizeConstraint',hint)
clamp.MaxTextSize = 18

local function label(parent,name,text,size,position,anchor,color,textColor,fontSize)
    local item = Instance.new('TextLabel',parent)
    item.Name, item.Text, item.Size, item.Position, item.AnchorPoint = name,text,size,position,anchor
    item.BackgroundTransparency = color and .12 or 1
    if color then item.BackgroundColor3 = color end
    item.TextColor3, item.TextSize, item.Font = textColor,fontSize,Enum.Font.GothamBold
    return item
end
local cream, ink = Color3.fromRGB(255,241,207),Color3.fromRGB(19,29,38)
local receiptColor = Color3.fromRGB(255,219,119)
local receiptUntil = 0
replicated:WaitForChild('CluckersSaleReceipt').OnClientEvent:Connect(function(count, paid)
    local receiptText = string.format('KFS sale: %d %s  |  +$%d',count,count == 1 and 'drumstick' or 'drumsticks',paid)
    receiptUntil = os.clock()+3
    hint.Text, hint.TextColor3 = receiptText,receiptColor
end)
local wallet = label(gui,'Wallet','',UDim2.fromOffset(150,34),UDim2.new(1,-14,0,12),Vector2.new(1,0),ink,cream,13)
Instance.new('UICorner',wallet)
local savings = label(gui,'Savings','',UDim2.fromOffset(150,22),UDim2.new(1,-14,0,50),Vector2.new(1,0),ink,cream,12)
savings.Visible = false
Instance.new('UICorner',savings)
local map = Instance.new('Frame',gui)
map.Name, map.Size, map.BackgroundColor3 = 'TownMap',UDim2.fromOffset(136,136),Color3.fromRGB(50,72,63)
map.BorderSizePixel, map.ClipsDescendants = 0,true
if input.TouchEnabled then
    map.AnchorPoint, map.Position = Vector2.zero,UDim2.fromOffset(14,12)
else
    map.AnchorPoint, map.Position = Vector2.new(0,1),UDim2.new(0,14,1,-87)
end
local outline = Instance.new('UIStroke',map)
outline.Color, outline.Thickness = Color3.fromRGB(215,221,198),2
local north = label(map,'North','N',UDim2.fromOffset(14,14),UDim2.fromOffset(8,8),Vector2.new(.5,.5),nil,cream,10)
north.ZIndex = 4
local arrow = label(map,'Heading','▲',UDim2.fromOffset(15,15),UDim2.fromScale(.5,.5),Vector2.new(.5,.5),nil,Color3.new(1,1,1),14)
arrow.ZIndex, arrow.TextStrokeTransparency, arrow.Visible = 5,0,false
local function mapPosition(pos)
    return UDim2.fromScale(math.clamp(.5+pos.X/240,.045,.955),math.clamp(.5+pos.Z/240,.045,.955))
end
local colors = {KFS=Color3.fromRGB(159,55,43), Garage=Color3.fromRGB(49,92,136), Home=Color3.fromRGB(121,77,140), Car=Color3.fromRGB(31,110,101), Farm=Color3.fromRGB(104,89,47), Plaza=Color3.fromRGB(63,93,112), Bank=Color3.fromRGB(119,92,50)}
local pinText = {KFS='KFS', Garage='G', Home='H', Car='C', Farm='FARM', Plaza='PLZ', Bank='$'}
local drawn = {}
local function drawPin(pin)
    if not pin:IsA('Vector3Value') or drawn[pin] then return end
    local kind = pin:GetAttribute('Kind')
    if kind == 'Road' or kind == 'Water' then
        local size = pin:GetAttribute('Footprint')
        if typeof(size) ~= 'Vector3' then return end
        local lane = Instance.new('Frame',map)
        lane.Name, lane.AnchorPoint, lane.Position = pin.Name,Vector2.new(.5,.5),mapPosition(pin.Value)
        lane.Size, lane.BorderSizePixel = UDim2.fromScale(size.X/240,size.Z/240),0
        lane.BackgroundColor3 = kind == 'Water' and Color3.fromRGB(75,150,173) or ink
        lane.ZIndex = kind == 'Water' and 1 or 2
        drawn[pin] = lane
    elseif pinText[kind] then
        local wide = kind=='KFS' or kind=='Farm' or kind=='Plaza'
        local icon = label(map,pin.Name,pinText[kind],UDim2.fromOffset(wide and 27 or 13,13),mapPosition(pin.Value),Vector2.new(.5,.5),colors[kind],cream,9)
        icon.ZIndex = 3
        Instance.new('UICorner',icon).CornerRadius = UDim.new(0,3)
        drawn[pin] = icon
    end
end
local mapData = replicated:WaitForChild('CluckersMap')
mapData.ChildAdded:Connect(drawPin)
for _, pin in mapData:GetChildren() do drawPin(pin) end

local guide = label(gui,'FirstDelivery','',UDim2.fromOffset(150,44),UDim2.new(1,-14,0,50),Vector2.new(1,0),ink,cream,12)
guide.TextWrapped, guide.Visible = true,false
Instance.new('UICorner',guide)
local ring = Instance.new('Frame',map)
ring.Name, ring.AnchorPoint, ring.BackgroundTransparency = 'DeliveryWaypoint',Vector2.new(.5,.5),1
ring.ZIndex, ring.Visible = 4,false
Instance.new('UICorner',ring).CornerRadius = UDim.new(0,5)
local ringStroke = Instance.new('UIStroke',ring)
ringStroke.Color, ringStroke.Thickness = Color3.fromRGB(255,211,100),2
local deliveryTargets = {
    car = {'Car Pickup','Get a car',21,14,80},
    farm = {'Cluckers Farm','Find chickens',35,19,140},
    sell = {'KFS Sell Bay','Sell at KFS',35,15,125},
}
local townRoutes = {
    {'Cluckers Farm','Cluckers Farm',35,19,140},
    {'KFS Sell Bay','KFS Sell Bay',35,15,125},
    {'Garage','Roost Motor Works',21,16,125},
    {'Savings Drive-through','Roost Savings',21,17,125},
}
local guiService = game:GetService('GuiService')
local function mapButton(parent,name,text,w,h,pos)
    local button = Instance.new('TextButton',parent)
    button.Name, button.Text, button.Size, button.Position = name,text,UDim2.fromOffset(w,h),pos
    button.BackgroundColor3, button.TextColor3 = Color3.fromRGB(33,57,67),cream
    button.Font, button.TextSize = Enum.Font.GothamBold,12
    Instance.new('UICorner',button).CornerRadius = UDim.new(0,6)
    return button
end
local touch = input.TouchEnabled
local mapMenuText = touch and 'Town routes' or 'Town routes [M / Y]'
local mapMenu = mapButton(gui,'RouteMenuButton',mapMenuText,136,32,
    touch and UDim2.fromOffset(14,155) or UDim2.new(0,14,1,-260))
mapMenu.Visible, mapMenu.Selectable = false,false
local directory = Instance.new('Frame',gui)
directory.Name, directory.Size = 'RouteMenu',touch and UDim2.fromOffset(270,106) or UDim2.fromOffset(136,172)
directory.BackgroundColor3, directory.Visible = ink,false
directory.AnchorPoint = touch and Vector2.zero or Vector2.new(0,1)
directory.Position = touch and UDim2.fromOffset(14,191) or UDim2.new(0,154,1,-87)
Instance.new('UICorner',directory).CornerRadius = UDim.new(0,7)
local routeButtons = {}
local selectedRoute
local previousSelection
local function setDirectory(open, controller)
    if not open and table.find(routeButtons,guiService.SelectedObject) then
        guiService.SelectedObject = previousSelection
    end
    directory.Visible = open
    mapMenu.Text = open and 'Close routes' or mapMenuText
    if open and controller then
        previousSelection = guiService.SelectedObject
        guiService.SelectedObject = routeButtons[1]
    elseif not open then
        previousSelection = nil
    end
end
for i = 1,#townRoutes+1 do
    local route = townRoutes[i]
    local x = touch and i > 3 and 140 or 6
    local row = touch and (i-1)%3 or i-1
    local button = mapButton(directory,'Route'..i,route and route[2] or 'Clear waypoint',124,28,UDim2.fromOffset(x,6+row*33))
    button.Selectable = true
    routeButtons[i] = button
    button.Activated:Connect(function()
        if not directory.Visible or not player:GetAttribute('Cluckers_FirstDelivery') then return end
        selectedRoute = route
        setDirectory(false)
    end)
end
for i, button in routeButtons do
    if touch then
        -- Wrap within each column; only cross to a button on the same row.
        local first, last = i <= 3 and 1 or 4, i <= 3 and 3 or #routeButtons
        button.NextSelectionUp = routeButtons[i > first and i-1 or last]
        button.NextSelectionDown = routeButtons[i < last and i+1 or first]
        button.NextSelectionLeft = i > 3 and routeButtons[i-3] or button
        button.NextSelectionRight = i <= 3 and routeButtons[i+3] or button
    else
        button.NextSelectionUp = routeButtons[i-1] or routeButtons[#routeButtons]
        button.NextSelectionDown = routeButtons[i+1] or routeButtons[1]
    end
end
mapMenu.Activated:Connect(function()
    if mapMenu.Visible then setDirectory(not directory.Visible) end
end)
actions:BindAction('CluckersTownRoutes',function(_,state,key)
    if not mapMenu.Visible then return Enum.ContextActionResult.Pass end
    if state == Enum.UserInputState.Begin then
        setDirectory(not directory.Visible,key.KeyCode == Enum.KeyCode.ButtonY)
    end
    return Enum.ContextActionResult.Sink
end,false,Enum.KeyCode.M,Enum.KeyCode.ButtonY)
local deliveryColor, routeColor = ringStroke.Color,Color3.fromRGB(112,226,210)
-- One private, inert anchor for the tutorial or the selected town route.
-- Close players see the normal interaction prompt, not competing markers.
local beaconAnchor = Instance.new('Part')
beaconAnchor.Name, beaconAnchor.Size = 'FirstDeliveryAnchor',Vector3.new(.2,.2,.2)
beaconAnchor.Anchored, beaconAnchor.Transparency = true,1
beaconAnchor.CanCollide, beaconAnchor.CanTouch, beaconAnchor.CanQuery = false,false,false
beaconAnchor.CastShadow = false
beaconAnchor.Parent = workspace
local beacon = Instance.new('BillboardGui',gui)
beacon.Name, beacon.Adornee = 'FirstDeliveryBeacon',beaconAnchor
beacon.Size, beacon.StudsOffsetWorldSpace = UDim2.fromOffset(118,30),Vector3.new(0,6,0)
beacon.AlwaysOnTop, beacon.Enabled = false,false
local beaconText = label(beacon,'Landmark','',UDim2.fromScale(1,1),UDim2.fromScale(0,0),Vector2.zero,ink,cream,14)
Instance.new('UICorner',beaconText)
local beaconStroke = Instance.new('UIStroke',beaconText)
beaconStroke.Color, beaconStroke.Thickness = ringStroke.Color,1.5
local lastPin
local rode = false
player.CharacterAdded:Connect(function()
    rode, selectedRoute = false,nil
    setDirectory(false)
end)
local function updateGuide(tracked, role, sticks)
    if role == 'Driver' or role == 'Gunner' then rode = true end
    local delivered = player:GetAttribute('Cluckers_FirstDelivery') == true
    mapMenu.Visible = delivered
    if not delivered and directory.Visible then setDirectory(false) end
    local target = delivered and selectedRoute or nil
    if not delivered and sticks then
        target = deliveryTargets[sticks.Value > 0 and 'sell' or rode and 'farm' or 'car']
    end
    local pin = tracked and target and mapData:FindFirstChild(target[1])
    guide.Visible, ring.Visible = not not pin,not not pin
    if not pin then
        beacon.Enabled = false
        return
    end
    local _, caption, ringWidth, near, far = table.unpack(target)
    local delta = pin.Value-tracked.Position
    local range = Vector2.new(delta.X,delta.Z).Magnitude
    local distance = math.floor(range+.5)
    local text = string.format('%s: %s\n%d studs away',delivered and 'Waypoint' or 'First delivery',caption,distance)
    if guide.Text ~= text then guide.Text = text end
    local markerColor = delivered and routeColor or deliveryColor
    ringStroke.Color, beaconStroke.Color = markerColor,markerColor
    ring.Size, ring.Position = UDim2.fromOffset(ringWidth,21),mapPosition(pin.Value)
    if pin ~= lastPin then
        beaconAnchor.CFrame, lastPin = CFrame.new(pin.Value),pin
    end
    if beaconText.Text ~= caption then beaconText.Text = caption end
    beacon.Enabled = range >= near and range <= far
end
local function updateDashboard(role)
    local character = player.Character
    local root = character and character:FindFirstChild('HumanoidRootPart')
    local humanoid = character and character:FindFirstChildOfClass('Humanoid')
    local tracked = humanoid and humanoid.SeatPart or root
    arrow.Visible = tracked ~= nil
    if tracked then
        arrow.Position = mapPosition(tracked.Position)
        local look = tracked.CFrame.LookVector
        arrow.Rotation = math.deg(math.atan2(look.X,-look.Z))
    end
    local stats = player:FindFirstChild('leaderstats')
    local cash = stats and stats:FindFirstChild('Cash')
    local sticks = stats and stats:FindFirstChild('Drumsticks')
    updateGuide(tracked,role,sticks)
    local saved = 0
    if cash and sticks then
        local text = string.format('$%d  |  %d drumsticks',cash.Value,sticks.Value)
        if wallet.Text ~= text then wallet.Text = text end
        saved = player:GetAttribute('Cluckers_Savings') or 0
    elseif wallet.Text ~= '' then
        wallet.Text = ''
    end
    local savingsText = saved > 0 and string.format('Saved: $%d',saved) or ''
    if savings.Text ~= savingsText then savings.Text = savingsText end
    if savings.Visible ~= (saved > 0) then
        savings.Visible = saved > 0
        guide.Position = UDim2.new(1,-14,0,savings.Visible and 76 or 50)
    end
end
local function drivingRole()
    local humanoid = player.Character and player.Character:FindFirstChildOfClass('Humanoid')
    local seat = humanoid and humanoid.SeatPart
    return seat and seat:GetAttribute('CluckersSeat')
end
local function canFire(role)
    return role == 'Gunner' or (role == 'Driver' and player:GetAttribute('Cluckers_roof'))
end
local function plunger(_, state)
    if not canFire(drivingRole()) then return Enum.ContextActionResult.Pass end
    if state == Enum.UserInputState.Begin then
        local camera = workspace.CurrentCamera
        if camera then
            local aim = camera.ViewportSize * .5
            local ray = input.PreferredInput == Enum.PreferredInput.KeyboardAndMouse and player:GetMouse().UnitRay
                or camera:ViewportPointToRay(aim.X,aim.Y)
            fire:FireServer(ray.Origin + ray.Direction*250)
        end
    end
    return Enum.ContextActionResult.Sink
end
-- ViewportPointToRay uses the full viewport, not the inset HUD area.
local aimGui = Instance.new('ScreenGui',gui.Parent)
aimGui.Name, aimGui.ResetOnSpawn = 'CluckersAim',false
aimGui.ScreenInsets = Enum.ScreenInsets.None
aimGui.Enabled = false
local reticle = label(aimGui,'Reticle','+',UDim2.fromOffset(24,24),UDim2.fromScale(.5,.5),Vector2.new(.5,.5),nil,cream,22)
reticle.TextStrokeTransparency = 0
local fireBound = false
local controls = require(player:WaitForChild('PlayerScripts'):WaitForChild('PlayerModule')):GetControls()
local function driveAxis(value)
    -- Keep keyboard endpoints, but ignore stick drift and preserve partial motion.
    local magnitude = math.clamp((math.abs(value)-.2)/.8,0,1)
    return math.sign(value)*magnitude
end
local elapsed = 0
game:GetService('RunService').RenderStepped:Connect(function(dt)
    elapsed += dt
    if elapsed < .1 then return end
    elapsed = 0
    local role = drivingRole()
    updateDashboard(role)
    local armed = not not canFire(role)
    aimGui.Enabled = armed and input.PreferredInput ~= Enum.PreferredInput.KeyboardAndMouse
    if armed ~= fireBound then
        fireBound = armed
        if armed then
            actions:BindAction('CluckersPlunger',plunger,true,Enum.KeyCode.Q,Enum.KeyCode.ButtonR2)
            actions:SetTitle('CluckersPlunger','Plunge')
            actions:SetPosition('CluckersPlunger',UDim2.new(1,-120,1,-188))
        else
            actions:UnbindAction('CluckersPlunger')
        end
    end
    if os.clock() >= receiptUntil then
        hint.TextColor3 = cream
        if role == 'Gunner' then
            hint.Text = 'Gunner | Aim the camera or mouse, then press Q / R2 / Plunge'
        elseif role == 'Driver' then
            hint.Text = armed and 'Driver | Press Q / R2 / Plunge to fire' or 'Driver | Sell at KFS to earn upgrades'
        else
            hint.Text = 'Get a car or ride shotgun | KFS pays $10 per drumstick'
        end
    end
    if role ~= 'Driver' then return end
    local move = controls:GetMoveVector()
    drive:FireServer(driveAxis(-move.Z), driveAxis(move.X))
end)
