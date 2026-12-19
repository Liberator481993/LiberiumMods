--[[
    Liberium Store Integration Installer
    Personal patch for the user's installed NeoMloader Script Manager 2.1 ARZMOD.

    What it changes:
    - Routes the in-game Mods Store tab to the Liberium-owned store.
    - Removes the rewarded-ad call from the download path.
    - Restricts store-page navigation to the Liberium store origin.
    - Validates script filenames and public HTTPS download hosts.
    - Downloads to a temporary file and keeps a rollback copy when updating.

    Run once from NeoMloader. Restart the game after a successful patch.
    The original Script Manager is backed up and is not deleted.
]]

script_name('Liberium Store Integration')
script_author('Liberium')
script_version('0.1.0')
script_description('Connects the in-game Script Manager to the personal Liberium Mods store')

local STORE_URL = 'https://liberator481993.github.io/LiberiumMods/store'
local MANAGER_NAME = 'Script Manager.lua'

local function log(message)
    local line = '[Liberium Store] ' .. tostring(message)
    if type(sampAddChatMessage) == 'function' then
        pcall(sampAddChatMessage, line, 0xFF9B7CFF)
    else
        print(line)
    end
end

local function readAll(path)
    local file, err = io.open(path, 'rb')
    if not file then return nil, err end
    local data = file:read('*a')
    file:close()
    return data
end

local function writeAll(path, data)
    local file, err = io.open(path, 'wb')
    if not file then return false, err end
    local ok, writeErr = file:write(data)
    file:close()
    if not ok then return false, writeErr end
    return true
end

local function replaceOnce(source, oldText, newText)
    local first, last = source:find(oldText, 1, true)
    if not first then return nil, 'Не найден фрагмент: ' .. oldText:sub(1, 70) end
    if source:find(oldText, last + 1, true) then
        return nil, 'Фрагмент встречается несколько раз; безопасная замена отменена.'
    end
    return source:sub(1, first - 1) .. newText .. source:sub(last + 1)
end

local function buildPatchedSource(source)
    if source:find("script_version('2.1 ARZMOD')", 1, true) == nil then
        return nil, 'Версия Script Manager не совпадает с проверенной 2.1 ARZMOD. Файл не изменён.'
    end

    local alreadyPatched = source:find(STORE_URL, 1, true) ~= nil
    if alreadyPatched and source:find('showAds() -- udalenie etoi stroki', 1, true) == nil then
        return source, 'Уже подключён к Liberium.'
    end

    local oldUrls = 'windowUrls = {"https://app.arzmod.com", "https://mods.radarebot.hhos.net"}'
    local newUrls = 'windowUrls = {"' .. STORE_URL .. '"}'
    local updated, err = replaceOnce(source, oldUrls, newUrls)
    if not updated then return nil, err end
    source = updated

    source, err = replaceOnce(
        source,
        'showAds() -- udalenie etoi stroki ostavit razraba bez edi na 100 dneu',
        '-- Liberium: downloads do not require ads or VIP.'
    )
    if not source then return nil, err end

    local allowedStart = source:find('function isAllowedUrl(url)', 1, true)
    local allowedEnd = source:find('\nfunction showSwipeLeftHint()', allowedStart or 1, true)
    if not allowedStart or not allowedEnd then
        return nil, 'Не найден блок isAllowedUrl; безопасная замена отменена.'
    end

    local replacement = [[
function isSafeLiberiumScriptName(name)
    if type(name) ~= 'string' or #name < 5 or #name > 110 then return false end
    if name:find('/', 1, true) or name:find(string.char(92), 1, true) or name:find('..', 1, true) then return false end
    if name:find('[^%w%._ %-]') then return false end
    local lower = name:lower()
    return lower:match('%.lua

function isAllowedLiberiumDownloadUrl(url)
    if type(url) ~= 'string' or not url:match('^https://') then return false end
    local host = url:match('^https://([^/:?#]+)')
    local path = url:match('^https://[^/]+(/[^?#]*)') or ''
    if not host then return false end
    host = host:lower()
    local allowed = host == 'app.arzmod.com'
        or host == 'raw.githubusercontent.com'
        or host == 'github.com'
        or host == 'githubusercontent.com'
        or host:match('%.githubusercontent%.com$') ~= nil
        or host == 'cdn.jsdelivr.net'
    if not allowed then return false end
    local lowerPath = path:lower()
    return lowerPath:match('%.lua$') ~= nil or lowerPath:match('%.txt$') ~= nil
end

function isLiberiumScriptPayload(path)
    local file = io.open(path, 'rb')
    if not file then return false end
    local head = (file:read(512) or ''):lower()
    file:close()
    head = head:gsub('^' .. string.char(239, 187, 191), '')
    if head:match('^%s*<!doctype') or head:match('^%s*<html')
        or head:match('^%s*<?xml') or head:match('^%s*{')
        or head:match('^%s*%[') or head:lower():match('^%s*not found')
        or head:lower():match('^%s*forbidden') or head:lower():match('^%s*access denied')
        or head:match('^%s*404[%s:]') or #head < 4 then
        return false
    end
    return true
end

function isAllowedUrl(url)
    local base = "]] .. STORE_URL .. [["
    return type(url) == 'string' and string.sub(url, 1, #base) == base
end
]]
    source = source:sub(1, allowedStart - 1) .. replacement .. source:sub(allowedEnd + 1)

    local oldTaskCheck = 'local function isTaskCancelled() if canceledTasks[json.task] then return true else return false end end'
    local newTaskCheck = oldTaskCheck .. [[
                      if not isSafeLiberiumScriptName(json.name)
                          or not isAllowedLiberiumDownloadUrl(json.url)
                          or json.zip == true then
                        stage = "error"
                        filename = "Недопустимый файл или источник"
                        notifyUpdate()
                        return
                      end]]
    source, err = replaceOnce(source, oldTaskCheck, newTaskCheck)
    if not source then return nil, err end

    local oldProgress = [[
                          if type == "downloading" then
                            stage = "loading"
                            progress = pos/total_size*100
                            notifyUpdate()
                          elseif type == "finished" then]]
    local newProgress = [[
                          if type == "downloading" then
                            local maxBytes = 5 * 1024 * 1024
                            local received = tonumber(pos) or 0
                            local total = tonumber(total_size) or 0
                            if received > maxBytes or total > maxBytes then
                              os.remove(tempPath)
                              stage = "error"
                              filename = "Файл больше 5 МБ"
                              notifyUpdate()
                              return false
                            end
                            stage = "loading"
                            progress = total > 0 and received/total*100 or 0
                            notifyUpdate()
                          elseif type == "finished" then]]
    source, err = replaceOnce(source, oldProgress, newProgress)
    if not source then return nil, err end

    local oldDownload = 'downloadToFile(json.url, jsonModPath..json.name, function(type, pos, total_size)'
    local newDownload = 'local tempPath = jsonModPath..json.name..".liberium.tmp"\n                        downloadToFile(json.url, tempPath, function(type, pos, total_size)'
    source, err = replaceOnce(source, oldDownload, newDownload)
    if not source then return nil, err end

    local oldSuccess = [[
                            else
                              progress = 100
                              stage = "completed"
                              notifyUpdate()
                              wv.executeJS(data.browserid, "window.app.setModInstalled(\""..json.name.."\", true)")
                              if json.type == "mod" then 
                                script.load(jsonModPath..json.name) 
                              end
                            end]]
    local newSuccess = [[
                            else
                              local targetPath = jsonModPath..json.name
                              local backupPath = targetPath..".liberium.bak"
                              local oldFile = lfs.attributes(targetPath) ~= nil
                              if oldFile and json.type == "mod" and targetPath:lower():match("%.lua$") then
                                unloadScriptByName(targetPath)
                              end
                              os.remove(backupPath)
                              local hadBackup = false
                              if oldFile then
                                hadBackup = os.rename(targetPath, backupPath) and true or false
                                if not hadBackup then
                                  os.remove(tempPath)
                                  stage = "error"
                                  filename = "Не удалось сохранить резервную копию"
                                  notifyUpdate()
                                  return false
                                end
                              end
                              if not isLiberiumScriptPayload(tempPath) then
                                os.remove(tempPath)
                                if hadBackup then os.rename(backupPath, targetPath) end
                                stage = "error"
                                filename = "Сервер вернул не Lua/TXT файл"
                                notifyUpdate()
                                return false
                              end
                              if not os.rename(tempPath, targetPath) then
                                os.remove(tempPath)
                                if hadBackup then os.rename(backupPath, targetPath) end
                                stage = "error"
                                filename = "Не удалось заменить файл"
                                notifyUpdate()
                                return false
                              end
                              progress = 100
                              stage = "completed"
                              notifyUpdate()
                              wv.executeJS(data.browserid, "window.app.setModInstalled(\""..json.name.."\", true)")
                              if json.type == "mod" and targetPath:lower():match("%.lua$") then
                                script.load(targetPath)
                              end
                            end]]
    source, err = replaceOnce(source, oldSuccess, newSuccess)
    if not source then return nil, err end

    local oldCancel = [[
                          if isTaskCancelled() then
                            stage = "cancelled"
                            progress = 0
                            filename = "Отменено"
                            notifyUpdate()
                            return false
                          end]]
    local newCancel = [[
                          if isTaskCancelled() then
                            os.remove(tempPath)
                            stage = "cancelled"
                            progress = 0
                            filename = "Отменено"
                            notifyUpdate()
                            return false
                          end]]
    source, err = replaceOnce(source, oldCancel, newCancel)
    if not source then return nil, err end

    local oldError = [[
                          elseif type == "error" then
                            stage = "error"
                            notifyUpdate()
                          end]]
    local newError = [[
                          elseif type == "error" then
                            os.remove(tempPath)
                            stage = "error"
                            notifyUpdate()
                          end]]
    source, err = replaceOnce(source, oldError, newError)
    if not source then return nil, err end

    return source, 'Патч подготовлен.'
end

local function install()
    if type(getWorkingDirectory) ~= 'function' then
        log('NeoMloader working directory недоступен.')
        return
    end

    local managerPath = getWorkingDirectory() .. '/' .. MANAGER_NAME
    local original, readErr = readAll(managerPath)
    if not original then
        log('Не найден ' .. MANAGER_NAME .. ': ' .. tostring(readErr))
        log('Положи оригинальный Script Manager.lua в папку neomloader и повтори.')
        return
    end

    local patched, status = buildPatchedSource(original)
    if not patched then
        log(status)
        return
    end
    if patched == original then
        log(status)
        return
    end

    local backupPath = managerPath .. '.liberium-original.bak'
    local backup = io.open(backupPath, 'rb')
    if not backup then
        local ok, backupErr = writeAll(backupPath, original)
        if not ok then
            log('Не удалось создать резервную копию: ' .. tostring(backupErr))
            return
        end
    else
        backup:close()
    end

    local tempPath = managerPath .. '.liberium.tmp'
    local ok, writeErr = writeAll(tempPath, patched)
    if not ok then
        log('Не удалось записать временный файл: ' .. tostring(writeErr))
        return
    end

    local verify = readAll(tempPath)
    if verify ~= patched then
        os.remove(tempPath)
        log('Проверка временного файла не прошла; оригинал сохранён.')
        return
    end

    local stagedBackup = managerPath .. '.liberium-previous.tmp'
    os.remove(stagedBackup)
    local moved = os.rename(managerPath, stagedBackup)
    if not moved then
        os.remove(tempPath)
        log('Не удалось безопасно заменить Script Manager.lua.')
        return
    end

    local promoted = os.rename(tempPath, managerPath)
    if not promoted then
        os.rename(stagedBackup, managerPath)
        os.remove(tempPath)
        log('Не удалось применить патч; оригинал восстановлен.')
        return
    end

    os.remove(stagedBackup)
    log('Готово: Script Manager подключён к Liberium Store.')
    log('Оригинал сохранён: ' .. MANAGER_NAME .. '.liberium-original.bak')
    log('Полностью перезапусти Arizona Mobile, чтобы открыть новый магазин.')
end

function main()
    wait(1500)
    install()
end
) ~= nil or lower:match('%.txt

function isAllowedLiberiumDownloadUrl(url)
    if type(url) ~= 'string' or not url:match('^https://') then return false end
    local host = url:match('^https://([^/:?#]+)')
    local path = url:match('^https://[^/]+(/[^?#]*)') or ''
    if not host then return false end
    host = host:lower()
    local allowed = host == 'app.arzmod.com'
        or host == 'raw.githubusercontent.com'
        or host == 'github.com'
        or host == 'githubusercontent.com'
        or host:match('%.githubusercontent%.com$') ~= nil
        or host == 'cdn.jsdelivr.net'
    if not allowed then return false end
    local lowerPath = path:lower()
    return lowerPath:match('%.lua$') ~= nil or lowerPath:match('%.txt$') ~= nil
end

function isLiberiumScriptPayload(path)
    local file = io.open(path, 'rb')
    if not file then return false end
    local head = (file:read(512) or ''):lower()
    file:close()
    if head:match('^%s*<!doctype') or head:match('^%s*<html') or head:match('^%s*{') then
        return false
    end
    return #head > 0
end

function isAllowedUrl(url)
    local base = "]] .. STORE_URL .. [["
    return type(url) == 'string' and string.sub(url, 1, #base) == base
end
]]
    source = source:sub(1, allowedStart - 1) .. replacement .. source:sub(allowedEnd + 1)

    local oldTaskCheck = 'local function isTaskCancelled() if canceledTasks[json.task] then return true else return false end end'
    local newTaskCheck = oldTaskCheck .. [[
                      if not isSafeLiberiumScriptName(json.name)
                          or not isAllowedLiberiumDownloadUrl(json.url)
                          or json.zip == true then
                        stage = "error"
                        filename = "Недопустимый файл или источник"
                        notifyUpdate()
                        return
                      end]]
    source, err = replaceOnce(source, oldTaskCheck, newTaskCheck)
    if not source then return nil, err end

    local oldProgress = [[
                          if type == "downloading" then
                            stage = "loading"
                            progress = pos/total_size*100
                            notifyUpdate()
                          elseif type == "finished" then]]
    local newProgress = [[
                          if type == "downloading" then
                            local maxBytes = 5 * 1024 * 1024
                            local received = tonumber(pos) or 0
                            local total = tonumber(total_size) or 0
                            if received > maxBytes or total > maxBytes then
                              os.remove(tempPath)
                              stage = "error"
                              filename = "Файл больше 5 МБ"
                              notifyUpdate()
                              return false
                            end
                            stage = "loading"
                            progress = total > 0 and received/total*100 or 0
                            notifyUpdate()
                          elseif type == "finished" then]]
    source, err = replaceOnce(source, oldProgress, newProgress)
    if not source then return nil, err end

    local oldDownload = 'downloadToFile(json.url, jsonModPath..json.name, function(type, pos, total_size)'
    local newDownload = 'local tempPath = jsonModPath..json.name..".liberium.tmp"\n                        downloadToFile(json.url, tempPath, function(type, pos, total_size)'
    source, err = replaceOnce(source, oldDownload, newDownload)
    if not source then return nil, err end

    local oldSuccess = [[
                            else
                              progress = 100
                              stage = "completed"
                              notifyUpdate()
                              wv.executeJS(data.browserid, "window.app.setModInstalled(\""..json.name.."\", true)")
                              if json.type == "mod" then 
                                script.load(jsonModPath..json.name) 
                              end
                            end]]
    local newSuccess = [[
                            else
                              local targetPath = jsonModPath..json.name
                              local backupPath = targetPath..".liberium.bak"
                              local oldFile = lfs.attributes(targetPath) ~= nil
                              if oldFile and json.type == "mod" and targetPath:lower():match("%.lua$") then
                                unloadScriptByName(targetPath)
                              end
                              os.remove(backupPath)
                              local hadBackup = false
                              if oldFile then hadBackup = os.rename(targetPath, backupPath) and true or false end
                              if not isLiberiumScriptPayload(tempPath) then
                                os.remove(tempPath)
                                if hadBackup then os.rename(backupPath, targetPath) end
                                stage = "error"
                                filename = "Сервер вернул не Lua/TXT файл"
                                notifyUpdate()
                                return false
                              end
                              if not os.rename(tempPath, targetPath) then
                                if hadBackup then os.rename(backupPath, targetPath) end
                                stage = "error"
                                filename = "Не удалось заменить файл"
                                notifyUpdate()
                                return false
                              end
                              progress = 100
                              stage = "completed"
                              notifyUpdate()
                              wv.executeJS(data.browserid, "window.app.setModInstalled(\""..json.name.."\", true)")
                              if json.type == "mod" and targetPath:lower():match("%.lua$") then
                                script.load(targetPath)
                              end
                            end]]
    source, err = replaceOnce(source, oldSuccess, newSuccess)
    if not source then return nil, err end

    local oldCancel = [[
                          if isTaskCancelled() then
                            stage = "cancelled"
                            progress = 0
                            filename = "Отменено"
                            notifyUpdate()
                            return false
                          end]]
    local newCancel = [[
                          if isTaskCancelled() then
                            os.remove(tempPath)
                            stage = "cancelled"
                            progress = 0
                            filename = "Отменено"
                            notifyUpdate()
                            return false
                          end]]
    source, err = replaceOnce(source, oldCancel, newCancel)
    if not source then return nil, err end

    local oldError = [[
                          elseif type == "error" then
                            stage = "error"
                            notifyUpdate()
                          end]]
    local newError = [[
                          elseif type == "error" then
                            os.remove(tempPath)
                            stage = "error"
                            notifyUpdate()
                          end]]
    source, err = replaceOnce(source, oldError, newError)
    if not source then return nil, err end

    return source, 'Патч подготовлен.'
end

local function install()
    if type(getWorkingDirectory) ~= 'function' then
        log('NeoMloader working directory недоступен.')
        return
    end

    local managerPath = getWorkingDirectory() .. '/' .. MANAGER_NAME
    local original, readErr = readAll(managerPath)
    if not original then
        log('Не найден ' .. MANAGER_NAME .. ': ' .. tostring(readErr))
        log('Положи оригинальный Script Manager.lua в папку neomloader и повтори.')
        return
    end

    local patched, status = buildPatchedSource(original)
    if not patched then
        log(status)
        return
    end
    if patched == original then
        log(status)
        return
    end

    local backupPath = managerPath .. '.liberium-original.bak'
    local backup = io.open(backupPath, 'rb')
    if not backup then
        local ok, backupErr = writeAll(backupPath, original)
        if not ok then
            log('Не удалось создать резервную копию: ' .. tostring(backupErr))
            return
        end
    else
        backup:close()
    end

    local tempPath = managerPath .. '.liberium.tmp'
    local ok, writeErr = writeAll(tempPath, patched)
    if not ok then
        log('Не удалось записать временный файл: ' .. tostring(writeErr))
        return
    end

    local verify = readAll(tempPath)
    if verify ~= patched then
        os.remove(tempPath)
        log('Проверка временного файла не прошла; оригинал сохранён.')
        return
    end

    local stagedBackup = managerPath .. '.liberium-previous.tmp'
    os.remove(stagedBackup)
    local moved = os.rename(managerPath, stagedBackup)
    if not moved then
        os.remove(tempPath)
        log('Не удалось безопасно заменить Script Manager.lua.')
        return
    end

    local promoted = os.rename(tempPath, managerPath)
    if not promoted then
        os.rename(stagedBackup, managerPath)
        os.remove(tempPath)
        log('Не удалось применить патч; оригинал восстановлен.')
        return
    end

    os.remove(stagedBackup)
    log('Готово: Script Manager подключён к Liberium Store.')
    log('Оригинал сохранён: ' .. MANAGER_NAME .. '.liberium-original.bak')
    log('Полностью перезапусти Arizona Mobile, чтобы открыть новый магазин.')
end

function main()
    wait(1500)
    install()
end
) ~= nil
end

function isAllowedLiberiumDownloadUrl(url)
    if type(url) ~= 'string' or not url:match('^https://') then return false end
    local host = url:match('^https://([^/:?#]+)')
    local path = url:match('^https://[^/]+(/[^?#]*)') or ''
    if not host then return false end
    host = host:lower()
    local allowed = host == 'app.arzmod.com'
        or host == 'raw.githubusercontent.com'
        or host == 'github.com'
        or host == 'githubusercontent.com'
        or host:match('%.githubusercontent%.com$') ~= nil
        or host == 'cdn.jsdelivr.net'
    if not allowed then return false end
    local lowerPath = path:lower()
    return lowerPath:match('%.lua$') ~= nil or lowerPath:match('%.txt$') ~= nil
end

function isLiberiumScriptPayload(path)
    local file = io.open(path, 'rb')
    if not file then return false end
    local head = (file:read(512) or ''):lower()
    file:close()
    if head:match('^%s*<!doctype') or head:match('^%s*<html') or head:match('^%s*{') then
        return false
    end
    return #head > 0
end

function isAllowedUrl(url)
    local base = "]] .. STORE_URL .. [["
    return type(url) == 'string' and string.sub(url, 1, #base) == base
end
]]
    source = source:sub(1, allowedStart - 1) .. replacement .. source:sub(allowedEnd + 1)

    local oldTaskCheck = 'local function isTaskCancelled() if canceledTasks[json.task] then return true else return false end end'
    local newTaskCheck = oldTaskCheck .. [[
                      if not isSafeLiberiumScriptName(json.name)
                          or not isAllowedLiberiumDownloadUrl(json.url)
                          or json.zip == true then
                        stage = "error"
                        filename = "Недопустимый файл или источник"
                        notifyUpdate()
                        return
                      end]]
    source, err = replaceOnce(source, oldTaskCheck, newTaskCheck)
    if not source then return nil, err end

    local oldProgress = [[
                          if type == "downloading" then
                            stage = "loading"
                            progress = pos/total_size*100
                            notifyUpdate()
                          elseif type == "finished" then]]
    local newProgress = [[
                          if type == "downloading" then
                            local maxBytes = 5 * 1024 * 1024
                            local received = tonumber(pos) or 0
                            local total = tonumber(total_size) or 0
                            if received > maxBytes or total > maxBytes then
                              os.remove(tempPath)
                              stage = "error"
                              filename = "Файл больше 5 МБ"
                              notifyUpdate()
                              return false
                            end
                            stage = "loading"
                            progress = total > 0 and received/total*100 or 0
                            notifyUpdate()
                          elseif type == "finished" then]]
    source, err = replaceOnce(source, oldProgress, newProgress)
    if not source then return nil, err end

    local oldDownload = 'downloadToFile(json.url, jsonModPath..json.name, function(type, pos, total_size)'
    local newDownload = 'local tempPath = jsonModPath..json.name..".liberium.tmp"\n                        downloadToFile(json.url, tempPath, function(type, pos, total_size)'
    source, err = replaceOnce(source, oldDownload, newDownload)
    if not source then return nil, err end

    local oldSuccess = [[
                            else
                              progress = 100
                              stage = "completed"
                              notifyUpdate()
                              wv.executeJS(data.browserid, "window.app.setModInstalled(\""..json.name.."\", true)")
                              if json.type == "mod" then 
                                script.load(jsonModPath..json.name) 
                              end
                            end]]
    local newSuccess = [[
                            else
                              local targetPath = jsonModPath..json.name
                              local backupPath = targetPath..".liberium.bak"
                              local oldFile = lfs.attributes(targetPath) ~= nil
                              if oldFile and json.type == "mod" and targetPath:lower():match("%.lua$") then
                                unloadScriptByName(targetPath)
                              end
                              os.remove(backupPath)
                              local hadBackup = false
                              if oldFile then hadBackup = os.rename(targetPath, backupPath) and true or false end
                              if not isLiberiumScriptPayload(tempPath) then
                                os.remove(tempPath)
                                if hadBackup then os.rename(backupPath, targetPath) end
                                stage = "error"
                                filename = "Сервер вернул не Lua/TXT файл"
                                notifyUpdate()
                                return false
                              end
                              if not os.rename(tempPath, targetPath) then
                                if hadBackup then os.rename(backupPath, targetPath) end
                                stage = "error"
                                filename = "Не удалось заменить файл"
                                notifyUpdate()
                                return false
                              end
                              progress = 100
                              stage = "completed"
                              notifyUpdate()
                              wv.executeJS(data.browserid, "window.app.setModInstalled(\""..json.name.."\", true)")
                              if json.type == "mod" and targetPath:lower():match("%.lua$") then
                                script.load(targetPath)
                              end
                            end]]
    source, err = replaceOnce(source, oldSuccess, newSuccess)
    if not source then return nil, err end

    local oldCancel = [[
                          if isTaskCancelled() then
                            stage = "cancelled"
                            progress = 0
                            filename = "Отменено"
                            notifyUpdate()
                            return false
                          end]]
    local newCancel = [[
                          if isTaskCancelled() then
                            os.remove(tempPath)
                            stage = "cancelled"
                            progress = 0
                            filename = "Отменено"
                            notifyUpdate()
                            return false
                          end]]
    source, err = replaceOnce(source, oldCancel, newCancel)
    if not source then return nil, err end

    local oldError = [[
                          elseif type == "error" then
                            stage = "error"
                            notifyUpdate()
                          end]]
    local newError = [[
                          elseif type == "error" then
                            os.remove(tempPath)
                            stage = "error"
                            notifyUpdate()
                          end]]
    source, err = replaceOnce(source, oldError, newError)
    if not source then return nil, err end

    return source, 'Патч подготовлен.'
end

local function install()
    if type(getWorkingDirectory) ~= 'function' then
        log('NeoMloader working directory недоступен.')
        return
    end

    local managerPath = getWorkingDirectory() .. '/' .. MANAGER_NAME
    local original, readErr = readAll(managerPath)
    if not original then
        log('Не найден ' .. MANAGER_NAME .. ': ' .. tostring(readErr))
        log('Положи оригинальный Script Manager.lua в папку neomloader и повтори.')
        return
    end

    local patched, status = buildPatchedSource(original)
    if not patched then
        log(status)
        return
    end
    if patched == original then
        log(status)
        return
    end

    local backupPath = managerPath .. '.liberium-original.bak'
    local backup = io.open(backupPath, 'rb')
    if not backup then
        local ok, backupErr = writeAll(backupPath, original)
        if not ok then
            log('Не удалось создать резервную копию: ' .. tostring(backupErr))
            return
        end
    else
        backup:close()
    end

    local tempPath = managerPath .. '.liberium.tmp'
    local ok, writeErr = writeAll(tempPath, patched)
    if not ok then
        log('Не удалось записать временный файл: ' .. tostring(writeErr))
        return
    end

    local verify = readAll(tempPath)
    if verify ~= patched then
        os.remove(tempPath)
        log('Проверка временного файла не прошла; оригинал сохранён.')
        return
    end

    local stagedBackup = managerPath .. '.liberium-previous.tmp'
    os.remove(stagedBackup)
    local moved = os.rename(managerPath, stagedBackup)
    if not moved then
        os.remove(tempPath)
        log('Не удалось безопасно заменить Script Manager.lua.')
        return
    end

    local promoted = os.rename(tempPath, managerPath)
    if not promoted then
        os.rename(stagedBackup, managerPath)
        os.remove(tempPath)
        log('Не удалось применить патч; оригинал восстановлен.')
        return
    end

    os.remove(stagedBackup)
    log('Готово: Script Manager подключён к Liberium Store.')
    log('Оригинал сохранён: ' .. MANAGER_NAME .. '.liberium-original.bak')
    log('Полностью перезапусти Arizona Mobile, чтобы открыть новый магазин.')
end

function main()
    wait(1500)
    install()
end
