#!/usr/bin/env python3
"""Run a bash script on tw-relay-1 via egress CONNECT proxy. Script from stdin."""
import os
import subprocess
import sys
from urllib.parse import urlparse, unquote

proxy = urlparse(os.environ["https_proxy"])
auth = ""
if proxy.username:
    auth = f",proxyauth={unquote(proxy.username)}:{unquote(proxy.password or '')}"
proxy_cmd = f"socat - PROXY:{proxy.hostname}:%h:%p,proxyport={proxy.port}{auth}"
script = sys.stdin.read()
cmd = [
    "ssh",
    "-o", f"ProxyCommand={proxy_cmd}",
    "-o", "IdentitiesOnly=yes",
    "-i", os.path.expanduser("~/.ssh/id_ed25519"),
    "-o", "StrictHostKeyChecking=accept-new",
    "-o", "ConnectTimeout=20",
    "muse@35.194.171.46",
    "bash -s",
]
r = subprocess.run(cmd, input=script, text=True, timeout=120)
sys.exit(r.returncode)
