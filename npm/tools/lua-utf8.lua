-- Headless subset used by Modules/Common.lua to format numbers.
local function chars(s)
    local t = {}
    for c in s:gmatch("[%z\1-\127\194-\244][\128-\191]*") do t[#t+1] = c end
    return t
end
local function reverse(s)
    local t = chars(s)
    for i=1,math.floor(#t/2) do t[i],t[#t-i+1] = t[#t-i+1],t[i] end
    return table.concat(t)
end
return { reverse = reverse, gsub = string.gsub, find = string.find,
    sub = function(s, i) return table.concat(chars(s), "", i) end }
