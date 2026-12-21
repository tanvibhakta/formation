"""Run with python3 -B tests/test_freedom_proxy.py. No real network writes."""
import errno
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hot-sauce" / "hammerspoon"))
import freedom_proxy as proxy


class ProxyTests(unittest.TestCase):
    def setUp(self):
        self.domains = ["*.local", "freedom.to", "169.254/16"]
        self.saved = {("iPhone USB", "webproxy"): proxy.ENDPOINT,
                      ("Tailscale", "securewebproxy"): proxy.ENDPOINT,
                      ("iPhone USB", "securewebproxy"): ("127.0.0.1", 8888),
                      ("Wi-Fi", "webproxy"): ("other.example", 7769)}
        self.live = False
        self.connected = True
        self.writes = []
        for name, fn in (("run", self.command), ("freedom_off", lambda: True)):
            stub = patch.object(proxy, name, fn)
            stub.start()
            self.addCleanup(stub.stop)

    def command(self, binary, *args, stdin=None):
        if binary == proxy.SCUTIL:
            if stdin:
                self.assertEqual(stdin, "show State:/Network/Service/AB-CD/Proxies\n")
                return ("<dictionary> {\n  HTTPSEnable : 1\n  HTTPSPort : 7769\n"
                        "  HTTPSProxy : 127.0.0.1\n}") if self.live else ""
            if args == ("--nc", "list"):
                state = "Connected" if self.connected else "Disconnected"
                return f'* ({state}) AB-CD VPN (io.tailscale.ipn.macsys) "Tailscale"'
            if args == ("--nc", "status", "AB-CD"):
                return "Connected" if self.connected else "Disconnected"
            self.writes.append(args)
            return ""

        self.assertEqual(binary, proxy.NETWORKSETUP)
        op = args[0]
        if op == "-listallnetworkservices":
            return "header\nWi-Fi\n*iPhone USB\nTailscale"
        if op == "-getproxybypassdomains":
            return "\n".join(self.domains) or "There aren't any bypass domains set on Wi-Fi."
        if op.startswith("-get"):
            addr = self.saved.get((args[1], op[4:]))
            if not addr:
                return "Enabled: No\nServer: 127.0.0.1\nPort: 7769"
            return f"Enabled: Yes\nServer: {addr[0]}\nPort: {addr[1]}"
        self.writes.append(args)
        if op == "-setproxybypassdomains":
            self.domains = list(args[2:])
        else:
            self.assertEqual(args[2], "off")
            del self.saved[args[1], op[4:-5]]

    def test_exact_endpoint_only_and_idempotent(self):
        proxy.reconcile()
        self.assertEqual(self.writes, [("-setwebproxystate", "iPhone USB", "off"),
                                       ("-setsecurewebproxystate", "Tailscale", "off")])
        self.assertEqual(proxy.reconcile()["changes"], [])

    def test_active_block_preserves_existing_domains_and_proxies(self):
        self.saved["Wi-Fi", "webproxy"] = proxy.ENDPOINT
        original = self.domains[:]
        self.live = True
        with patch.object(proxy, "freedom_off", return_value=False):
            proxy.reconcile()
            proxy.reconcile()
        self.assertEqual(self.domains, original + [proxy.PORTAL])
        self.assertEqual(len(self.writes), 1)

    def test_relaunch_aborts_cleanup(self):
        self.live = True
        with patch.object(proxy, "freedom_off", side_effect=[True, False]):
            proxy.reconcile()
        self.assertFalse(self.writes)

    @patch("time.sleep")
    def test_only_refresh_live_tunnel_once(self, sleep):
        self.saved.clear()
        self.domains = [proxy.PORTAL]
        self.live = True
        self.assertTrue(proxy.reconcile()["refreshed"])
        proxy.reconcile(skip_refresh=True)
        self.connected = False
        proxy.reconcile()
        self.assertEqual(self.writes, [("--nc", "stop", "AB-CD")])

    def test_empty_bypass_list(self):
        self.saved.clear()
        self.domains.clear()
        proxy.reconcile()
        self.assertEqual(self.domains, [proxy.PORTAL])


class GuardTests(unittest.TestCase):
    @patch("socket.socket")
    @patch("subprocess.run")
    def test_only_clean_up_when_no_process_and_port_refused(self, process, sock):
        probe = sock.return_value.__enter__.return_value
        for status, error, safe in [(0, errno.ECONNREFUSED, False), (2, errno.ECONNREFUSED, False),
                                    (1, 0, False), (1, errno.ETIMEDOUT, False),
                                    (1, errno.ECONNREFUSED, True)]:
            process.return_value.returncode = status
            probe.connect_ex.return_value = error
            self.assertEqual(proxy.freedom_off(), safe)


if __name__ == "__main__":
    unittest.main()
