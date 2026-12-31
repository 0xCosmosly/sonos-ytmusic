#!/usr/bin/env python3
"""
Sonos YouTube Music Controller — Agent-Agnostic Edition
Searches YouTube via yt-dlp, downloads audio, streams to Sonos via UPnP/SOAP.
Supports multi-room speaker discovery and detached background HTTP serving.
"""

import sys
import subprocess
import json
import re
import os
import signal
import socket
import tempfile
import threading
import time
import urllib.request
from urllib.parse import urlparse
import xml.etree.ElementTree as ET
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path

DEFAULT_SPEAKER = os.environ.get("SONOS_SPEAKER", "")
SONOS_IP = os.environ.get("SONOS_IP", "")
SERVE_PORT = int(os.environ.get("SONOS_SERVE_PORT", "8765"))
CACHE_DIR = Path(tempfile.gettempdir()) / "sonos-ytmusic"
PID_FILE = CACHE_DIR / "server.pid"


def get_local_ip():
    """Find local IP address reachable on the local subnet."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def parse_zone_group_state(xml_text):
    """Parse UPnP ZoneGroupTopology GetZoneGroupState SOAP XML into speaker dicts."""
    speakers = []
    seen_ips = set()
    try:
        outer_root = ET.fromstring(xml_text)
        state_el = outer_root.find(".//ZoneGroupState")
        if state_el is None or not state_el.text:
            return speakers

        inner_root = ET.fromstring(state_el.text)
        for group in inner_root.findall(".//ZoneGroup"):
            coordinator_uuid = group.attrib.get("Coordinator", "")
            members = group.findall("ZoneGroupMember")
            coordinator_ip = None
            group_members = []

            for member in members:
                location = member.attrib.get("Location", "")
                parsed = urlparse(location)
                ip = parsed.hostname
                if not ip:
                    continue
                uuid = member.attrib.get("UUID", "")
                if uuid and uuid == coordinator_uuid:
                    coordinator_ip = ip
                if member.attrib.get("Invisible") == "1":
                    continue
                zone_name = member.attrib.get("ZoneName", "").strip()
                group_members.append({
                    "ip": ip,
                    "name": zone_name or f"Sonos ({ip})",
                    "is_coordinator": bool(uuid and uuid == coordinator_uuid),
                })

            for m in group_members:
                if m["ip"] in seen_ips:
                    continue
                seen_ips.add(m["ip"])
                if coordinator_ip:
                    m["coordinator_ip"] = coordinator_ip
                speakers.append(m)
    except Exception:
        pass
    return speakers


def get_zone_group_speakers(ip, timeout=2.0):
    """Query a Sonos speaker's ZoneGroupTopology service for all zone names."""
    body = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"'
        ' s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
        '<s:Body>'
        '<u:GetZoneGroupState xmlns:u="urn:schemas-upnp-org:service:ZoneGroupTopology:1">'
        '</u:GetZoneGroupState>'
        '</s:Body>'
        '</s:Envelope>'
    )
    req = urllib.request.Request(
        f"http://{ip}:1400/ZoneGroupTopology/Control",
        data=body.encode("utf-8"),
        headers={
            "Content-Type": 'text/xml; charset="utf-8"',
            "SOAPAction": '"urn:schemas-upnp-org:service:ZoneGroupTopology:1#GetZoneGroupState"',
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return parse_zone_group_state(resp.read().decode("utf-8", errors="replace"))
    except Exception:
        return []


def discover_sonos_speakers(timeout=2.0):
    """Discover all Sonos speakers on the local network via SSDP and ZoneGroupTopology."""
    speakers = []
    msg = (
        'M-SEARCH * HTTP/1.1\r\n'
        'HOST: 239.255.255.250:1900\r\n'
        'MAN: "ssdp:discover"\r\n'
        'MX: 1\r\n'
        'ST: urn:schemas-upnp-org:device:ZonePlayer:1\r\n\r\n'
    )
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    sock.settimeout(timeout)
    seen_ips = []
    seen_ip_set = set()

    try:
        sock.sendto(msg.encode(), ("239.255.255.250", 1900))
        start = time.time()
        while time.time() - start < timeout:
            try:
                data, addr = sock.recvfrom(2048)
                ip = addr[0]
                if ip in seen_ip_set:
                    continue
                seen_ip_set.add(ip)
                seen_ips.append(ip)
            except socket.timeout:
                break
    except Exception:
        pass
    finally:
        sock.close()

    if not seen_ips:
        return speakers

    # Try ZoneGroupTopology first for accurate zone names and coordinator info
    known_ips = set()
    for ip in seen_ips:
        zone_speakers = get_zone_group_speakers(ip, timeout=timeout)
        if zone_speakers:
            speakers.extend(zone_speakers)
            known_ips.update(s["ip"] for s in zone_speakers)
            break

    # Fall back to device_description.xml for any SSDP-discovered speaker not in ZoneGroupState
    for ip in seen_ips:
        if ip in known_ips:
            continue
        room_name = get_speaker_room_name(ip)
        speakers.append({
            "ip": ip,
            "name": room_name or f"Sonos ({ip})"
        })

    return speakers


def get_speaker_room_name(ip):
    """Fetch speaker room name from UPnP XML description."""
    try:
        url = f"http://{ip}:1400/xml/device_description.xml"
        with urllib.request.urlopen(url, timeout=2) as resp:
            root = ET.fromstring(resp.read())
            room = root.find(".//{urn:schemas-upnp-org:device-1-0}roomName")
            if room is not None and room.text:
                return room.text.strip()
    except Exception:
        pass
    return None


def _get_sonos_ip():
    return os.environ.get("SONOS_IP", "").strip()


def _get_default_speaker():
    return os.environ.get("SONOS_SPEAKER", "").strip()


def match_speaker_by_name(speakers, name):
    """Match a speaker by exact case-insensitive name, then substring."""
    needle = name.strip().lower()
    if not needle:
        return None
    for s in speakers:
        if s["name"].strip().lower() == needle:
            return s
    for s in speakers:
        if needle in s["name"].lower():
            return s
    return None


def format_speaker_list(speakers):
    return ", ".join(f"{s['name']} ({s['ip']})" for s in speakers)


def resolve_speaker_ip(target_name=None, volume=False):
    """Return (ip, room name). A named room is never swapped for another one.

    An "on <room>" name wins over SONOS_IP, which wins over SONOS_SPEAKER.
    Transport commands go to the group coordinator, volume to the room itself.
    Raises LookupError with the list of discovered speakers when a requested
    speaker name or SONOS_SPEAKER does not match any found speaker.
    """
    sonos_ip = _get_sonos_ip()
    requested_name = (target_name or "").strip()
    if not requested_name:
        if sonos_ip:
            return sonos_ip, f"Sonos ({sonos_ip})"
        requested_name = _get_default_speaker()

    speakers = discover_sonos_speakers(timeout=2.0)
    if not speakers and sonos_ip:
        speakers = get_zone_group_speakers(sonos_ip)

    if not speakers:
        return None, None

    if requested_name:
        selected = match_speaker_by_name(speakers, requested_name)
        if not selected:
            raise LookupError(
                f"No Sonos speaker matching '{requested_name}'. "
                f"Found speakers: {format_speaker_list(speakers)}"
            )
    else:
        # Prefer master playback rooms over bonded subwoofers/surrounds
        playback_speakers = [s for s in speakers if "sub" not in s["name"].lower()]
        selected = playback_speakers[0] if playback_speakers else speakers[0]

    ip = selected["ip"] if volume else selected.get("coordinator_ip") or selected["ip"]
    return ip, selected["name"]


# ── SOAP commands ──

def soap_request(ip, service, action, body):
    """Send a SOAP request to Sonos UPnP service."""
    try:
        r = subprocess.run([
            "curl", "-s", "-o", "/dev/null", "-w", "%{http_code}",
            "-X", "POST",
            f"http://{ip}:1400/MediaRenderer/{service}/Control",
            "-H", "Content-Type: text/xml; charset=\"utf-8\"",
            "-H", f'SOAPAction: "urn:schemas-upnp-org:service:{service}:1#{action}"',
            "-d", body
        ], capture_output=True, text=True, timeout=10)
        code = r.stdout.strip()
        return code == "200", f"HTTP {code}"
    except Exception as e:
        return False, str(e)


def sonos_play_uri(ip, uri):
    escaped = uri.replace("&", "&amp;")
    body = f'''<?xml version="1.0" encoding="utf-8"?>
<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"
  s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">
  <s:Body>
    <u:SetAVTransportURI xmlns:u="urn:schemas-upnp-org:service:AVTransport:1">
      <InstanceID>0</InstanceID>
      <CurrentURI>{escaped}</CurrentURI>
      <CurrentURIMetaData></CurrentURIMetaData>
    </u:SetAVTransportURI>
  </s:Body>
</s:Envelope>'''
    ok, err = soap_request(ip, "AVTransport", "SetAVTransportURI", body)
    if not ok:
        return False, f"SetAVTransportURI: {err}"

    return sonos_play(ip)


def sonos_play(ip):
    play_body = '''<?xml version="1.0" encoding="utf-8"?>
<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"
  s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">
  <s:Body>
    <u:Play xmlns:u="urn:schemas-upnp-org:service:AVTransport:1">
      <InstanceID>0</InstanceID>
      <Speed>1</Speed>
    </u:Play>
  </s:Body>
</s:Envelope>'''
    return soap_request(ip, "AVTransport", "Play", play_body)


def sonos_stop(ip):
    body = '''<?xml version="1.0" encoding="utf-8"?>
<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"
  s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">
  <s:Body>
    <u:Stop xmlns:u="urn:schemas-upnp-org:service:AVTransport:1">
      <InstanceID>0</InstanceID>
    </u:Stop>
  </s:Body>
</s:Envelope>'''
    return soap_request(ip, "AVTransport", "Stop", body)


def sonos_pause(ip):
    body = '''<?xml version="1.0" encoding="utf-8"?>
<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"
  s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">
  <s:Body>
    <u:Pause xmlns:u="urn:schemas-upnp-org:service:AVTransport:1">
      <InstanceID>0</InstanceID>
    </u:Pause>
  </s:Body>
</s:Envelope>'''
    return soap_request(ip, "AVTransport", "Pause", body)


def sonos_volume(ip, level):
    body = f'''<?xml version="1.0" encoding="utf-8"?>
<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"
  s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">
  <s:Body>
    <u:SetVolume xmlns:u="urn:schemas-upnp-org:service:RenderingControl:1">
      <InstanceID>0</InstanceID>
      <Channel>Master</Channel>
      <DesiredVolume>{level}</DesiredVolume>
    </u:SetVolume>
  </s:Body>
</s:Envelope>'''
    return soap_request(ip, "RenderingControl", "SetVolume", body)


def sonos_next(ip):
    body = '''<?xml version="1.0" encoding="utf-8"?>
<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"
  s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">
  <s:Body>
    <u:Next xmlns:u="urn:schemas-upnp-org:service:AVTransport:1">
      <InstanceID>0</InstanceID>
    </u:Next>
  </s:Body>
</s:Envelope>'''
    return soap_request(ip, "AVTransport", "Next", body)


def sonos_previous(ip):
    body = '''<?xml version="1.0" encoding="utf-8"?>
<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"
  s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">
  <s:Body>
    <u:Previous xmlns:u="urn:schemas-upnp-org:service:AVTransport:1">
      <InstanceID>0</InstanceID>
    </u:Previous>
  </s:Body>
</s:Envelope>'''
    return soap_request(ip, "AVTransport", "Previous", body)


def sonos_status(ip):
    """Fetch transport state (playing/paused/stopped) and track position."""
    body = '''<?xml version="1.0" encoding="utf-8"?>
<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"
  s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">
  <s:Body>
    <u:GetTransportInfo xmlns:u="urn:schemas-upnp-org:service:AVTransport:1">
      <InstanceID>0</InstanceID>
    </u:GetTransportInfo>
  </s:Body>
</s:Envelope>'''
    try:
        r = subprocess.run([
            "curl", "-s",
            "-X", "POST",
            f"http://{ip}:1400/MediaRenderer/AVTransport/Control",
            "-H", "Content-Type: text/xml; charset=\"utf-8\"",
            "-H", 'SOAPAction: "urn:schemas-upnp-org:service:AVTransport:1#GetTransportInfo"',
            "-d", body
        ], capture_output=True, text=True, timeout=5)
        m = re.search(r'<CurrentTransportState>([^<]+)</CurrentTransportState>', r.stdout)
        state = m.group(1) if m else "UNKNOWN"
        return True, state
    except Exception as e:
        return False, str(e)


# ── Search & Download ──

def search_youtube(query):
    """Search YouTube directly via yt-dlp."""
    try:
        result = subprocess.run(
            ["yt-dlp", "--print", "%(title)s\t%(id)s\t%(uploader)s",
             f"ytsearch3:{query}", "--no-download", "--quiet"],
            capture_output=True, text=True, timeout=20,
        )
        if result.returncode == 0 and result.stdout.strip():
            lines = result.stdout.strip().split("\n")
            parts = lines[0].split("\t")
            if len(parts) >= 2:
                return {
                    "title": parts[0],
                    "artist": parts[2] if len(parts) > 2 else "Unknown",
                    "video_id": parts[1],
                }, None
    except Exception as e:
        return None, str(e)
    return None, "No results found"


def download_audio(video_id, output_path):
    """Download audio — highest quality audio."""
    url = f"https://www.youtube.com/watch?v={video_id}"
    result = subprocess.run(
        [
            "yt-dlp",
            "-f", "bestaudio[ext=m4a]/bestaudio",
            "--extract-audio",
            "--audio-format", "m4a",
            "--audio-quality", "0",
            "-o", str(output_path),
            "--no-playlist",
            "--quiet",
            url,
        ],
        capture_output=True, text=True, timeout=120,
    )
    if result.returncode != 0:
        return f"Download failed: {result.stderr.strip()}"
    return None


def clean_cache():
    """Delete old audio files in cache."""
    if CACHE_DIR.exists():
        for f in CACHE_DIR.iterdir():
            if f.name == "server.pid":
                continue
            try:
                f.unlink()
            except Exception:
                pass


def kill_existing_server():
    """Kill running server via recorded PID or lsof port lookup."""
    if PID_FILE.exists():
        try:
            pid = int(PID_FILE.read_text().strip())
            os.kill(pid, signal.SIGTERM)
            time.sleep(0.2)
        except Exception:
            pass
        try:
            PID_FILE.unlink()
        except Exception:
            pass

    try:
        result = subprocess.run(
            ["lsof", "-ti", f":{SERVE_PORT}"],
            capture_output=True, text=True,
        )
        for pid_str in result.stdout.strip().split("\n"):
            if pid_str:
                try:
                    os.kill(int(pid_str), signal.SIGKILL)
                except Exception:
                    pass
        time.sleep(0.2)
    except Exception:
        pass


class QuietHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, directory=None, **kwargs):
        super().__init__(*args, directory=directory, **kwargs)

    def log_message(self, format, *args):
        pass


class ReusableHTTPServer(HTTPServer):
    allow_reuse_address = True
    allow_reuse_port = True


def run_standalone_server(directory):
    """Dedicated background HTTP server daemon."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    PID_FILE.write_text(str(os.getpid()))

    handler = lambda *args, **kwargs: QuietHandler(*args, directory=str(directory), **kwargs)
    server = ReusableHTTPServer(("0.0.0.0", SERVE_PORT), handler)
    try:
        server.serve_forever()
    except Exception:
        pass
    finally:
        if PID_FILE.exists():
            try:
                PID_FILE.unlink()
            except Exception:
                pass


def start_detached_server(file_path):
    """Start background HTTP server process and verify it is listening."""
    kill_existing_server()
    directory = file_path.parent
    local_ip = get_local_ip()

    # Launch daemon in detached session so calling agent CLI returns immediately
    subprocess.Popen(
        [sys.executable, __file__, "--serve-daemon", str(directory)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True
    )

    # Wait up to 3 seconds for server socket to accept connections
    for _ in range(30):
        try:
            with socket.create_connection(("127.0.0.1", SERVE_PORT), timeout=0.2):
                break
        except Exception:
            time.sleep(0.1)

    return f"http://{local_ip}:{SERVE_PORT}/{file_path.name}"


def parse_request(text):
    m = re.match(r'play\s+(.+?)\s+by\s+(.+?)\s+on\s+(.+)$', text, re.IGNORECASE)
    if m:
        return {"song": m.group(1), "artist": m.group(2), "speaker": m.group(3)}
    m = re.match(r'play\s+(.+?)\s+by\s+(.+)$', text, re.IGNORECASE)
    if m:
        return {"song": m.group(1), "artist": m.group(2), "speaker": None}
    m = re.match(r'play\s+(.+?)\s+on\s+(.+)$', text, re.IGNORECASE)
    if m:
        return {"song": m.group(1), "artist": None, "speaker": m.group(2)}
    m = re.match(r'play\s+(.+)$', text, re.IGNORECASE)
    if m:
        return {"song": m.group(1), "artist": None, "speaker": None}
    return None


def parse_control_request(text):
    """Parse playback control commands with optional 'on <speaker>' target."""
    m = re.match(
        r'^(pause|stop|resume|unpause|next|skip|prev|previous|status|info)(?:\s+on\s+(.+))?$',
        text,
        re.IGNORECASE,
    )
    if m:
        return {"action": m.group(1).lower(), "speaker": m.group(2).strip() if m.group(2) else None}

    m = re.match(r'^volume\s+(\d+)(?:\s+on\s+(.+))?$', text, re.IGNORECASE)
    if m:
        level = int(m.group(1))
        return {
            "action": "volume",
            "level": max(0, min(100, level)),
            "speaker": m.group(2).strip() if m.group(2) else None,
        }
    return None


def require_speaker(target_name=None, volume=False):
    try:
        ip, name = resolve_speaker_ip(target_name, volume=volume)
    except LookupError as e:
        print(f"❌ {e}")
        sys.exit(1)
    if not ip:
        print("❌ Could not find any Sonos speaker on local network.")
        print("Ensure your machine is connected to the same Wi-Fi, or set SONOS_IP.")
        sys.exit(1)
    return ip, name


def main():
    if len(sys.argv) < 2:
        print("Usage: sonos-ytmusic.py <command>")
        print("Examples:")
        print("  sonos-ytmusic.py 'play Dreams by Beck'")
        print("  sonos-ytmusic.py 'play Dreams on Living Room'")
        print("  sonos-ytmusic.py 'pause|stop|resume|next|previous|status|volume <0-100> [on <speaker>]'")
        print("  sonos-ytmusic.py speakers")
        sys.exit(1)

    # Internal flag for background server daemon
    if sys.argv[1] == "--serve-daemon":
        dir_to_serve = Path(sys.argv[2]) if len(sys.argv) > 2 else CACHE_DIR
        run_standalone_server(dir_to_serve)
        return

    request = " ".join(sys.argv[1:]).strip()
    request_lower = request.lower()

    # ── List discovered speakers ──
    if request_lower in ("speakers", "discover", "list"):
        print("Scanning for Sonos speakers on local network...")
        speakers = discover_sonos_speakers()
        default_speaker = _get_default_speaker().lower()
        if not speakers:
            print("No Sonos speakers detected.")
        else:
            matched_default = match_speaker_by_name(speakers, default_speaker) if default_speaker else None
            for s in speakers:
                default_mark = " (default)" if matched_default and s["ip"] == matched_default["ip"] else ""
                print(f"• {s['name']} — {s['ip']}{default_mark}")
        return

    # ── Playback Controls ──
    control = parse_control_request(request)
    if control:
        action = control["action"]
        ip, name = require_speaker(control["speaker"], volume=(action == "volume"))

        if action in ("pause", "stop"):
            ok, err = sonos_pause(ip) if action == "pause" else sonos_stop(ip)
            print(f"⏸️  {action.capitalize()}d playback on {name}" if ok else f"Error: {err}")
            return

        if action in ("resume", "unpause"):
            ok, err = sonos_play(ip)
            print(f"▶️  Resumed playback on {name}" if ok else f"Error: {err}")
            return

        if action in ("next", "skip"):
            ok, err = sonos_next(ip)
            print(f"⏭️  Skipped track on {name}" if ok else f"Error: {err}")
            return

        if action in ("prev", "previous"):
            ok, err = sonos_previous(ip)
            print(f"⏮️  Previous track on {name}" if ok else f"Error: {err}")
            return

        if action in ("status", "info"):
            ok, state = sonos_status(ip)
            print(f"🔊 Speaker: {name} ({ip}) | State: {state}" if ok else f"Error: {state}")
            return

        if action == "volume":
            level = control["level"]
            ok, err = sonos_volume(ip, level)
            print(f"🔈 Volume set to {level}% on {name}" if ok else f"Error: {err}")
            return

    # ── Play request ──
    parsed = parse_request(request)
    if not parsed:
        print(f"Could not parse: {request}")
        print("Try: 'play Dreams by Beck' or 'play Dreams on Living Room'")
        sys.exit(1)

    ip, name = require_speaker(parsed["speaker"])

    song = parsed["song"]
    artist = parsed["artist"]
    query = f"{song} {artist}" if artist else song
    label = f"{song} by {artist}" if artist else song

    print(f"🔍 Searching YouTube: {label}...")
    track, err = search_youtube(query)
    if err:
        print(f"❌ Search failed: {err}")
        sys.exit(1)
    print(f"🎵 Found: {track['title']} by {track['artist']}")

    # Clean old audio cache
    clean_cache()
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    audio_file = CACHE_DIR / "now-playing.m4a"

    print("⬇️  Downloading audio...")
    err = download_audio(track["video_id"], audio_file)
    if err:
        print(f"❌ {err}")
        sys.exit(1)

    actual = audio_file
    if not actual.exists():
        candidates = list(CACHE_DIR.glob("now-playing*"))
        actual = candidates[0] if candidates else None
        if not actual:
            print("❌ Download succeeded but file not found.")
            sys.exit(1)

    # Serve file via detached background HTTP daemon
    print("🚀 Starting local audio stream...")
    url = start_detached_server(actual)

    print(f"📡 Sending stream to {name}...")
    ok, err = sonos_play_uri(ip, url)
    if not ok:
        print(f"❌ Playback failed on {name}: {err}")
        sys.exit(1)

    print(f"✅ Now playing on {name}: {track['title']} by {track['artist']}")
    # Returns cleanly to caller (no hanging process)


if __name__ == "__main__":
    main()
