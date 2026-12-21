-- Watch both saved proxy settings and the live VPN copy. Run networksetup
-- outside Hammerspoon's main thread so clipboard and audio events stay responsive.
local helper = hs.fs.pathToAbsolute(hs.configdir .. "/init.lua"):match("(.*/)") .. "freedom_proxy.py"
local store = hs.network.configuration.open()
local running, pending, refreshed = nil, false, false

local function check()
  if running then
    pending = true
    return
  end
  local args = { "-B", helper }
  if refreshed then table.insert(args, "--skip-refresh") end
  running = hs.task.new("/usr/bin/python3", function(code, out, err)
    running = nil
    if code == 0 then
      local result = hs.json.decode(out)
      refreshed = result.refreshed or (refreshed and result.stuck)
      if #result.changes > 0 then
        print("Freedom proxy: " .. table.concat(result.changes, ", "))
      end
      hs.settings.set("freedomProxyLastCheck", os.date("%Y-%m-%d %H:%M:%S"))
    else
      print("Freedom proxy check failed: " .. err)
    end
    if pending then
      pending = false
      check()
    end
  end, args)
  if not running:start() then
    running = nil
    print("Could not start the Freedom proxy check")
  end
end

-- One network change can generate several Setup and State notifications.
local timer = hs.timer.delayed.new(1, check)
local function schedule() timer:start() end
store:monitorKeys({
  "^(Setup|State):/Network/Service/[^/]+/(VPN/)?Proxies$",
  "^State:/Network/Global/(IPv4|Proxies)$",
}, true):setCallback(schedule):start()

-- At termination Hammerspoon only guarantees the PID, not the app name.
local bundle = "com.80pct.FreedomPlatform"
local freedom = hs.application.applicationsForBundleID(bundle)[1]
local pid = freedom and freedom:pid()
FreedomProxyWatchers = {
  network = store,
  apps = hs.application.watcher.new(function(_, event, app)
    if event == hs.application.watcher.launched and app and app:bundleID() == bundle then
      pid = app:pid()
      schedule()
    elseif event == hs.application.watcher.terminated and pid and (not app or app:pid() == pid) then
      pid = nil
      schedule()
    end
  end):start(),
  wake = hs.caffeinate.watcher.new(function(event)
    if event == hs.caffeinate.watcher.systemDidWake then schedule() end
  end):start(),
}
schedule()
