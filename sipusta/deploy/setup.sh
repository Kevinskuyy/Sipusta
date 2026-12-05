#!/bin/bash
# setup.sh - menyiapkan SiPusta di EC2 (Amazon Linux 2023 / Ubuntu)
# Pemakaian: bash setup.sh   (dijalankan dari folder deploy/ di dalam repo)
set -e
REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"

echo "[1/4] Memasang paket..."
if command -v dnf >/dev/null; then sudo dnf install -y python3 python3-pip
else sudo apt-get update -y && sudo apt-get install -y python3 python3-pip python3-venv; fi

echo "[2/4] Menyiapkan virtualenv dan dependensi backend..."
python3 -m venv "$REPO_DIR/venv"
"$REPO_DIR/venv/bin/pip" install -q -r "$REPO_DIR/backend/requirements.txt" gunicorn

echo "[3/4] Menjalankan backend (port 5000) dan frontend (port 8080)..."
pkill -f "gunicorn.*app:app" 2>/dev/null || true
pkill -f "http.server 8080" 2>/dev/null || true
cd "$REPO_DIR/backend" && nohup "$REPO_DIR/venv/bin/gunicorn" -b 0.0.0.0:5000 -w 1 app:app > "$REPO_DIR/backend.log" 2>&1 &
cd "$REPO_DIR/frontend" && nohup python3 -m http.server 8080 > "$REPO_DIR/frontend.log" 2>&1 &
sleep 2

echo "[4/4] Cek kesehatan layanan..."
curl -s http://localhost:5000/api/health && echo
PUBLIC_IP=$(curl -s --max-time 2 http://checkip.amazonaws.com || echo "<IP-PUBLIK-EC2>")
echo "Frontend : http://$PUBLIC_IP:8080"
echo "Backend  : http://$PUBLIC_IP:5000/api/health"
echo "Catatan  : buka port 22, 5000, 8080 di Security Group. Ubah alamat backend di frontend/config.js."
