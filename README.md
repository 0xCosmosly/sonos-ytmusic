# 🎵 Sonos YT Music

AI agent skill and Python CLI that searches YouTube via `yt-dlp` and plays audio directly on your Sonos speakers over local UPnP/SOAP commands.

## What it does

- **On-demand YouTube playback:** Searches YouTube by song or artist and streams the highest-quality `m4a` audio to Sonos.
- **Direct local SOAP control:** Talks straight to port `1400` on your speaker without cloud subscriptions, OAuth, or Sonos developer keys.
- **Playback commands:** Play, pause, stop, skip, and set volume with plain-English terminal commands.
- **Auto-discovery or static IP:** Finds your speakers by room name over SSDP, or uses `SONOS_IP`. Add `on <room>` to a command, or set `SONOS_SPEAKER` for a default room.
- **100% local:** Streams from a temporary local HTTP server (`SONOS_SERVE_PORT`, default `8765`) inside your home network.

## Who it's for

Anyone with a Sonos speaker on Wi-Fi (or an AI coding agent like Hermes, OpenClaw, or Claude Code) who wants to play any song on YouTube from the terminal.

## Install

```bash
git clone https://github.com/0xCosmosly/sonos-ytmusic.git
```

```bash
brew install yt-dlp
```

Optional — set your speaker IP or name in your shell profile:

```bash
export SONOS_IP="192.168.1.100"
```

## How to use

1. Run a play request from the repo folder:

```bash
python3 sonos-ytmusic.py "play Dreams by Beck"
```

2. Control playback or volume:

```bash
python3 sonos-ytmusic.py "pause"
```

```bash
python3 sonos-ytmusic.py "next"
```

```bash
python3 sonos-ytmusic.py "volume 50"
```

## Requirements

- **Python 3**
- **`yt-dlp`** (`brew install yt-dlp` or `pip install yt-dlp`)
- **`curl`** and **`lsof`** (built into macOS)
- A **Sonos speaker** on the same local Wi-Fi network (reachable on port `1400`)

## FAQ

**Do I need a YouTube Music subscription or Sonos API key?**
No. `yt-dlp` resolves audio locally and `curl` sends standard UPnP/SOAP requests directly to your speaker.

**What if auto-discovery can't find my speaker?**
Set `export SONOS_IP="<speaker-ip>"` so the script connects straight to your speaker without multicast ping.

## For AI agents

- **What this is:** Single-file Python 3 CLI and agent skill ([SKILL.md](SKILL.md)) for YouTube-to-Sonos local streaming.
- **Install:** `git clone https://github.com/0xCosmosly/sonos-ytmusic.git` and install `yt-dlp`.
- **Entry point:** `sonos-ytmusic.py` (reads natural-language argument; see [SKILL.md](SKILL.md) for agent triggers).
- **Supported commands in `sonos-ytmusic.py`:** `play <song> [by <artist>] [on <speaker>]`, `pause`, `stop`, `next`, `skip`, `volume <0-100>` (each also takes `on <room>`).
- **Don't change:** Keep the SOAP `AVTransport:1` / `RenderingControl:1` payloads on port `1400` and keep temporary audio inside `tempfile.gettempdir()/sonos-ytmusic`.

## License

MIT — see [LICENSE](LICENSE).
