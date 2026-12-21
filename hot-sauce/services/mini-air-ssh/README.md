# Mac Mini ⇄ MacBook Air SSH

Lets the Mac Mini (`into-tanvibhakta.local`) and the MacBook Air
(`Tanvis-MacBook-Air.local`) SSH into each other with no restrictions, so
either can copy to or run commands on the other: for example, moving photo
work between them with `rsync`.

```sh
hot-sauce/services/mini-air-ssh/setup.sh
```

Run it from a Mac that can already SSH into both (the laptop). It puts each
machine's `~/.ssh/id_rsa.pub` in the other's `authorized_keys`, generating the
key if one is missing. It finishes by logging in both ways. Hostnames can be
overridden: `setup.sh MINI AIR`.

## Notes

- **Unrestricted on purpose.** No `from=` pinning, unlike `laptop-ssh`: Tanvi
  asked for a regular all-purpose key both ways (2026-12-16), and both Macs move
  between Wi-Fi and the Thunderbolt cable, which have different addresses.
- **Replaces temporary entries.** The first Mini→Air copy used a key limited
  to the cable (`from="169.254.0.0/16"`) that expired after 24 hours. The
  script drops any older line for the same key before adding the plain one,
  because sshd stops at the first line that matches the key.
- **Fastest transfer: Thunderbolt Bridge.** Connect a Thunderbolt/USB4 USB-C
  cable (a USB 2.0 charging cable won't work). Both Macs get a `169.254.x.x`
  address on `bridge0` (`ifconfig bridge0`). Then `rsync` to that address.
  macOS's built-in `openrsync` managed about 300 MB/s for 52 GB of photos,
  roughly 5× Wi-Fi.
- **Copying Hugging Face models: take the whole `~/.cache/huggingface/hub`.**
  A `models--org--name/` folder holds only symlinks. The weights live in the
  shared `hub/blobs/xx/<hash>` store one level up, so copying just the model
  folders leaves `model.safetensors` dangling (it "copies" 1 GB in 0 s).
