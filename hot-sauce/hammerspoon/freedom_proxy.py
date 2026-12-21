"""Keep the Wi-Fi login check direct and retire Freedom's proxy after quit."""
import errno
import json
import re
import socket
import subprocess
import sys
import time

NETWORKSETUP = "/usr/sbin/networksetup"
SCUTIL = "/usr/sbin/scutil"
PORTAL = "captive.apple.com"
ENDPOINT = ("127.0.0.1", 7769)


def run(*args, stdin=None):
    return subprocess.check_output(args, input=stdin, text=True).strip()


def freedom_off():
    # The privileged helper stays up even when the app has quit. A failed
    # process check or an ambiguous socket error must not disable a block.
    status = subprocess.run(["/usr/bin/pgrep", "-x", "Freedom|FreedomProxy"],
                            stdout=subprocess.DEVNULL).returncode
    if status != 1:
        return False
    with socket.socket() as probe:
        probe.settimeout(1)
        return probe.connect_ex(ENDPOINT) == errno.ECONNREFUSED


def wifi_login(changes):
    current = run(NETWORKSETUP, "-getproxybypassdomains", "Wi-Fi").splitlines()
    if current == ["There aren't any bypass domains set on Wi-Fi."]:
        current = []
    if PORTAL not in current:
        # Leave another proxy's bypass policy alone.
        for kind in ("webproxy", "securewebproxy"):
            if saved_endpoint("Wi-Fi", kind) not in (None, ENDPOINT):
                return
        run(NETWORKSETUP, "-setproxybypassdomains", "Wi-Fi", *current, PORTAL)
        if PORTAL not in run(NETWORKSETUP, "-getproxybypassdomains", "Wi-Fi").splitlines():
            raise RuntimeError("Wi-Fi did not retain the login exception")
        changes.append("added Wi-Fi login exception")


def saved_endpoint(service, kind):
    info = run(NETWORKSETUP, "-get" + kind, service)
    fields = dict(line.split(": ", 1) for line in info.splitlines() if ": " in line)
    if fields["Enabled"] == "Yes":
        return fields["Server"], int(fields["Port"])


def stuck_tailscale():
    # A connected tunnel can retain its previous State after Setup is clean.
    # 'tailscale status' itself can start the VPN, so only query macOS.
    for line in run(SCUTIL, "--nc", "list").splitlines():
        match = re.search(r"\(Connected\)\s+([0-9A-Fa-f-]+)\s+VPN \(io\.tailscale\.", line)
        if not match:
            continue
        uuid = match[1]
        state = run(SCUTIL, stdin=f"show State:/Network/Service/{uuid}/Proxies\n")
        fields = dict(re.findall(r"^  (\w+) : (.+)$", state, re.MULTILINE))
        for key in ("HTTP", "HTTPS"):
            if (fields.get(key + "Enable") == "1" and fields.get(key + "Proxy") == ENDPOINT[0]
                    and fields.get(key + "Port") == str(ENDPOINT[1])):
                return uuid


def reconcile(skip_refresh=False):
    changes = []
    # Use networksetup's names (e.g. iPhone USB, called iPhone in the plist).
    services = [s.removeprefix("*") for s in run(NETWORKSETUP, "-listallnetworkservices").splitlines()[1:]]
    if "Wi-Fi" in services:
        wifi_login(changes)
    result = {"changes": changes, "refreshed": False, "stuck": False}
    if not freedom_off():
        return result

    for name in services:
        for kind in ("webproxy", "securewebproxy"):
            if saved_endpoint(name, kind) == ENDPOINT:
                if not freedom_off():
                    return result
                run(NETWORKSETUP, "-set" + kind + "state", name, "off")
                if saved_endpoint(name, kind) == ENDPOINT:
                    raise RuntimeError(f"{name} still has the Freedom {kind}")
                changes.append(f"disabled {name} {kind}")

    uuid = stuck_tailscale()
    result["stuck"] = bool(uuid)
    if uuid and not skip_refresh and freedom_off():
        run(SCUTIL, "--nc", "stop", uuid)
        # On-demand normally reconnects by itself (0.7 seconds on this Mac).
        time.sleep(1)
        if run(SCUTIL, "--nc", "status", uuid).splitlines()[0] == "Disconnected":
            run(SCUTIL, "--nc", "start", uuid)
        changes.append("refreshed Tailscale")
        result["refreshed"] = True
    return result


if __name__ == "__main__":
    print(json.dumps(reconcile("--skip-refresh" in sys.argv)))
