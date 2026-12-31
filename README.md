# 🎵 Sonos YT Music

AI agent skill and Python CLI that searches YouTube via `yt-dlp` and plays audio directly on your Sonos speakers over local UPnP/SOAP commands.

## What it does

- **On-demand YouTube playback:** Searches YouTube by song or artist and streams the highest-quality `m4a` audio to Sonos.
- **Direct local SOAP control:** Talks straight to port `1400` on your speaker without cloud subscriptions, OAuth, or Sonos developer keys.
- **Playback commands:** Play, pause, stop, resume, skip, previous, status, speaker discovery, and volume control — optionally targeting a room with `on <speaker>`.
- **Auto-discovery or static IP:** Finds Sonos zone names on Wi-Fi via SSDP and UPnP `ZoneGroupTopology` (with `device_description.xml` fallback), or uses `SONOS_SPEAKER` / `SONOS_IP`.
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

Optional — set a default room name or static speaker IP in your shell profile:

```bash
export SONOS_SPEAKER="Kitchen"   # default room name (matched against Sonos zone names)
export SONOS_IP="192.168.1.100"  # optional manual IP override (used when no "on <room>" is given)
```

## How to use

1. Run a play request from the repo folder:

```bash
python3 sonos-ytmusic.py "play Dreams by Beck"
```

2. Play on a specific room, control playback, or list speakers:

```bash
python3 sonos-ytmusic.py "play Dreams on Kitchen"
```

```bash
python3 sonos-ytmusic.py "pause on Kitchen"
```

```bash
python3 sonos-ytmusic.py "resume"
```

```bash
python3 sonos-ytmusic.py "next"
```

```bash
python3 sonos-ytmusic.py "previous"
```

```bash
python3 sonos-ytmusic.py "volume 50"
```

```bash
python3 sonos-ytmusic.py "status"
```

```bash
python3 sonos-ytmusic.py "speakers"
```

## Requirements

- **Python 3**
- **`yt-dlp`** (`brew install yt-dlp` or `pip install yt-dlp`)
- **`curl`** and **`lsof`** (built into macOS)
- A **Sonos speaker** on the same local Wi-Fi network (reachable on port `1400`)

## FAQ

**Do I need a YouTube Music subscription or Sonos API key?**
No. `yt-dlp` resolves audio locally and `curl` sends standard UPnP/SOAP requests directly to your speaker.

**What if the speaker name doesn't match?**
The script prints an error listing every Sonos speaker it discovered instead of silently playing in the wrong room. Run `python3 sonos-ytmusic.py "speakers"` to see exact zone names.

**What if auto-discovery can't find my speaker?**
Set `export SONOS_IP="<speaker-ip>"` so the script connects straight to your speaker without multicast ping.

## For AI agents

- **What this is:** Single-file Python 3 CLI and agent skill ([SKILL.md](SKILL.md)) for YouTube-to-Sonos local streaming.
- **Install:** `git clone https://github.com/0xCosmosly/sonos-ytmusic.git` and install `yt-dlp`.
- **Entry point:** `sonos-ytmusic.py` (reads natural-language argument; see [SKILL.md](SKILL.md) for agent triggers).
- **Supported commands in `sonos-ytmusic.py`:** `play <song> [by <artist>] [on <speaker>]`, `pause [on <speaker>]`, `stop [on <speaker>]`, `resume|unpause [on <speaker>]`, `next|skip [on <speaker>]`, `previous|prev [on <speaker>]`, `volume <0-100> [on <speaker>]`, `status|info [on <speaker>]`, `speakers|discover|list`.
- **Environment variables:** `SONOS_SPEAKER` (default room name matched against discovered Sonos zone names), `SONOS_IP` (manual speaker IP override; explicit `on <room>` wins over `SONOS_IP`, which wins over `SONOS_SPEAKER`), `SONOS_SERVE_PORT` (local streaming port, default `8765`).
- **Don't change:** Keep the SOAP `AVTransport:1` / `RenderingControl:1` payloads on port `1400` and keep temporary audio inside `tempfile.gettempdir()/sonos-ytmusic`.

## License

MIT — see [LICENSE](LICENSE).
