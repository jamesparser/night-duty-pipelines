local player = game:GetService('Players').LocalPlayer
local replicated = game:GetService('ReplicatedStorage')
local drive = replicated:WaitForChild('CluckersDrive')
local fire = replicated:WaitForChild('CluckersFire')
local actions = game:GetService('ContextActionService')
local input = game:GetService('UserInputService')
local gui = Instance.new('ScreenGui',player:WaitForChild('PlayerGui'))
gui.Name, gui.ResetOnSpawn = 'CluckersHud',false
local hint = Instance.new('TextLabel',gui)
hint.AnchorPoint = Vector2.new(.5,1)
hint.Position, hint.Size = UDim2.new(.5,0,1,-32),UDim2.new(.9,0,0,40)
hint.BackgroundColor3, hint.BackgroundTransparency = Color3.fromRGB(21,31,38),.22
hint.TextColor3, hint.TextScaled = Color3.fromRGB(255,241,207),true
hint.Font = Enum.Font.GothamBold
Instance.new('UICorner',hint)
local clamp = Instance.new('UITextSizeConstraint',hint)
clamp.MaxTextSize = 18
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
local fireBound = false
local controls = require(player:WaitForChild('PlayerScripts'):WaitForChild('PlayerModule')):GetControls()
local elapsed = 0
game:GetService('RunService').RenderStepped:Connect(function(dt)
    elapsed += dt
    if elapsed < .1 then return end
    elapsed = 0
    local role = drivingRole()
    local armed = not not canFire(role)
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
    if role == 'Gunner' then
        hint.Text = 'Gunner | Aim the camera or mouse, then press Q / R2 / Plunge'
    elseif role == 'Driver' then
        hint.Text = armed and 'Driver | Press Q / R2 / Plunge to fire' or 'Driver | Sell at KFS to earn upgrades'
    else
        hint.Text = 'Get a car or ride shotgun | KFS pays $10 per drumstick'
    end
    if role ~= 'Driver' then return end
    local move = controls:GetMoveVector()
    local function axis(n) return math.abs(n) > .2 and math.sign(n) or 0 end
    drive:FireServer(axis(-move.Z), axis(move.X))
end)
