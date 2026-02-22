#!/usr/bin/env python3
"""Wait for bootstrap (port 8080) to respond to HTTP before exiting. Used at container start so Traefik does not return 502 on first request."""
import sys
import time
import urllib.request

port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
url = f"http://127.0.0.1:{port}/health"
deadline = time.monotonic() + 60
while time.monotonic() < deadline:
    try:
        req = urllib.request.Request(url)
        urllib.request.urlopen(req, timeout=5)
        sys.exit(0)
    except OSError:
        time.sleep(0.4)
sys.exit(1)
