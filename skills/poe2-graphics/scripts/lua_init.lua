-- LUA_INIT shim for macOS Homebrew LuaJIT: it only skips a "#!" first line,
-- but PoB's Launch.lua starts with "#@ SimpleGraphic". Comment that line out
-- (keeping line numbers) for loadfile/dofile. No repo files are modified.
local rawLoadfile, rawLoadstring = loadfile, loadstring
function loadfile(name)
	if not name then return rawLoadfile() end
	local f = io.open(name, "rb")
	if not f then return rawLoadfile(name) end
	local src = f:read("*a")
	f:close()
	if src:sub(1, 1) == "#" then
		src = "--" .. src
	end
	return rawLoadstring(src, "@" .. name)
end
function dofile(name)
	local fn = assert(loadfile(name))
	return fn()
end
