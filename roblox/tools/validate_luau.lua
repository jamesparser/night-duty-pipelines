local luau = require('@lune/luau')
local fs = require('@lune/fs')
for _, path in require('@lune/process').args do
    assert(#luau.compile(fs.readFile(path)) > 0)
    print('Compiled '..path)
end
