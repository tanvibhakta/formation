# Notes sync: `~/Notes` on every device, no cloud service

The notes vault (`iA Writer`, `Writing z10n`, `work`, `daily`, `scratch`) lives
in `~/Notes` on each Mac and on the phone. Obsidian and iA Writer both open it.
It replaced Dropbox, whose free plan allows 3 devices.

```
 Big MacBook Pro ─┐
                  ├── Syncthing ──  home server MacBook (hub, always on)  ── SFTP ──  phone (Autosync)
 MacBook Air ─────┘                 ~/Notes, 100.74.173.13 on Tailscale
```

- **The hub is the home server MacBook** (`Tanvis-MacBook-Pro`). It is always
  on, so a change on one device reaches the others while they sleep. Every
  other Mac shares the folder with the hub only.
- **Macs use Syncthing.** Folder id `notes`, at `~/Notes`. Each Mac reaches the
  hub at its Tailscale address first, so sync works away from home too.
- **The phone uses Autosync over SFTP**, straight into the hub's `~/Notes`.
  Autosync runs only on Android, which is why the Macs need Syncthing.

## Setup

On each Mac, hub first:

```sh
hot-sauce/services/notes-sync/setup.sh
```

It installs and starts Syncthing, creates `~/Notes` and its `.stignore`, adds
the folder, pairs with the hub, then checks the connection and prints how many
files are in. It is idempotent: on a Mac that has already joined it changes
nothing and needs no ssh.

### Adding a Mac

The first run on a new Mac tells the hub about it over ssh, so the new Mac
needs key access to the hub once:

```sh
ssh-copy-id Tanvis-MacBook-Pro.local
```

## The phone (Autosync)

In Autosync (the universal app; "Autosync for Dropbox" only speaks Dropbox),
add an account and a folder pair:

| Setting | Value |
| --- | --- |
| Account type | SFTP |
| Host | `100.74.173.13` (the hub on Tailscale; Tailscale must be on) |
| Port | `22` |
| Username | `tanvibhakta` |
| Password | the home server's login password |
| Remote folder | `/Users/tanvibhakta/Notes` |
| Local folder | the phone's vault folder |
| Sync method | two-way |

Then remove the old Dropbox folder pair, so only one service writes the vault.

- **SFTP is a paid Autosync feature**: a 14-day trial, then a one-time "Sync
  with FTP/SFTP" licence (₹650 in Dec 2026). Kept over Syncthing-Fork on
  16-17 Dec 2026, so the phone keeps the app it already used.
- **Tailscale must be connected** for `100.74.173.13` to answer; with it off,
  Autosync reports "failed to connect ... after 15000ms". Set Tailscale as the
  phone's always-on VPN.
- **Check the host key** when Autosync asks: it must match
  `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` on the hub.

On 17 Dec 2026 the phone's existing pair ("writing", `Documents/iA Writer`)
was repointed to `/Users/tanvibhakta/Notes/iA Writer`; its first sync moved 0
files, since the phone and the hub already matched.

## Traps

- **The file watcher missed every change on the Big MacBook Pro** (16 Dec
  2026; it works on the Air; cause unknown). The folder is rescanned every 60
  seconds, so a change still leaves within a minute. To check a Mac's watcher:
  create a file in `~/Notes` and look it up with
  `GET /rest/db/file?folder=notes&file=<path>` after 15 seconds.
- **Homebrew dropped Intel Macs** (formation#33). The hub is Intel, so
  `setup.sh` installs Syncthing's own signed release there (checksum checked,
  signed by Kastelo AB, team `LQE5SYM783`) and runs it from a LaunchAgent,
  `com.tanvi.syncthing`. That build upgrades itself.
- **An existing `~/Notes` is merged in.** On the Big MacBook Pro it already held
  `daily` and `scratch`; the first sync sent them to every device.
- **`.stignore` is not synced.** `setup.sh` writes the same one on every Mac:
  `.DS_Store` and Obsidian's per-device `workspace.json` files stay local.
- **`iA Writer/.git` is synced** as plain files. Commit from one Mac at a time.
- **iA Writer's library location can't be scripted**: it is a sandboxed app
  that stores a security-scoped bookmark. Set it once per Mac: Go → Add
  Location… → `~/Notes/iA Writer`, and again for `~/Notes/Writing z10n`; then
  right-click any old Dropbox location in the sidebar → Remove from Locations
  (that leaves the files alone).

## Moving off Dropbox (16 Dec 2026)

1. The hub's `~/Notes` was seeded from its Dropbox copy, after checking every
   file against the Big MacBook Pro's copy (`rsync -rcn`: same content).
2. Obsidian's vaults (`~/Library/Application Support/obsidian/obsidian.json`)
   and the Alfred weeknote workflow now point at `~/Notes`.
3. Dropbox is uninstalled only after the phone's Autosync pair is switched,
   with a last check that nothing changed in Dropbox in the meantime.
