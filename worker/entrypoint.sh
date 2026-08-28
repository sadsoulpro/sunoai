#!/bin/sh
set -eu
mkdir -p /data/chromium-profile /data/downloads /data/screenshots /data/artists
Xvfb :99 -screen 0 1440x900x24 -ac +extension GLX +render -noreset &
fluxbox >/tmp/fluxbox.log 2>&1 &
x11vnc -display :99 -forever -shared -nopw -rfbport 5900 >/tmp/x11vnc.log 2>&1 &
websockify --web=/usr/share/novnc/ 6080 localhost:5900 >/tmp/novnc.log 2>&1 &
if [ "${BROWSER_LOGIN_ONLY:-false}" = "true" ] && [ ! -f /data/chromium-profile/.manual-login-complete ]; then
    python -m worker.app.manual_login
fi
exec python -m worker.app.main
