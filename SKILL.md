---
name: sonos-ytmusic
version: 1.0.0
description: >
  Search and play any YouTube song or video directly on Sonos speakers using local UPnP/SOAP.
  Use when: (1) user asks to "play [song] on Sonos", "sonos play [artist]", "play [song] on [room]",
  (2) user wants to control playback ("pause sonos", "resume sonos", "volume 40 on sonos", "skip track", "status"),
  (3) user wants to discover available Sonos speakers on the local Wi-Fi.
author: 0xCosmosly
license: MIT
platforms: [macos, linux]
prerequisites:
  commands: [yt-dlp, curl, python3]
metadata:
  tags: [sonos, music, youtube, audio, upnp, smart-home]
---

# Sonos YTMusic 🎵

Play any track or video from YouTube directly on your Sonos speakers using local UPnP/SOAP commands.

Works with any AI agent framework (Hermes, Claude Code, Antigravity, Cursor, Codex, OpenClaw) or directly from the terminal.

## Agent Guidelines

1. **Verify Prerequisites**: Check that `yt-dlp`, `curl`, and `python3` are available.
2. **Auto-Discovery**: The tool automatically discovers Sonos speakers on the local Wi-Fi via SSDP and UPnP `ZoneGroupTopology` (with `device_description.xml` fallback). You do not need to require manual IP configuration unless SSDP multicast is blocked across VLANs.
3. **Targeting Rooms**: For playback or control commands, pass `"play <song> on <room>"` or `"pause on <room>"` (etc.). An explicit `on <room>` wins over `SONOS_IP`, which wins over `SONOS_SPEAKER`. The script matches exact case-insensitive zone names first, then substrings, and exits with an error listing all discovered speakers if no speaker matches. Volume commands target the named room itself, while transport commands go to its group coordinator.
4. **Non-Blocking Execution**: Audio streaming runs in a detached background daemon; commands return immediately upon starting playback.

## Core Commands

### 1. Playback

```bash
# Play song on default or auto-discovered speaker
python3 sonos-ytmusic.py "play [song name or URL]"

# Play specific artist
python3 sonos-ytmusic.py "play [artist name]"

# Target a specific Sonos speaker/room
python3 sonos-ytmusic.py "play [song] on Living Room"
```

### 2. Playback Control

```bash
# Pause / Stop (optionally target a room with "on <room>")
python3 sonos-ytmusic.py "pause"
python3 sonos-ytmusic.py "pause on Kitchen"
python3 sonos-ytmusic.py "stop"

# Resume playback
python3 sonos-ytmusic.py "resume"

# Next / Previous track (aliases: skip, prev)
python3 sonos-ytmusic.py "next"
python3 sonos-ytmusic.py "previous"

# Set volume (0-100)
python3 sonos-ytmusic.py "volume 45"
python3 sonos-ytmusic.py "volume 45 on Kitchen"

# Check current playback status (alias: info)
python3 sonos-ytmusic.py "status"
```

### 3. Speaker Discovery

```bash
# List all discovered Sonos speakers on the network
python3 sonos-ytmusic.py "speakers"
```

## Configuration (Optional)

- `SONOS_SPEAKER`: Optional default room name (e.g. `export SONOS_SPEAKER="Kitchen"`). Errors with the discovered speaker list if no match is found.
- `SONOS_IP`: Optional manual speaker IP override (used when no `on <room>` is specified; also used as a fallback topology query host if SSDP returns nothing).
- `SONOS_SERVE_PORT`: Local streaming port (default `8765`).
