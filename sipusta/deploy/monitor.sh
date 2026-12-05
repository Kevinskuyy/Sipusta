#!/bin/bash
# monitor.sh - skrip sederhana untuk menganalisis kondisi instance EC2
# Pemakaian: bash monitor.sh
echo "===== $(date '+%F %T') ====="
echo "Hostname : $(hostname)"
echo "OS       : $(grep PRETTY_NAME /etc/os-release | cut -d= -f2 | tr -d '\"')"
echo "Uptime   : $(uptime -p)"
echo "CPU load : $(cut -d' ' -f1-3 /proc/loadavg) (1/5/15 menit)"
echo "RAM      : $(free -m | awk '/Mem:/ {printf "%d MB terpakai dari %d MB (%.0f%%)", $3, $2, $3*100/$2}')"
echo "Disk (/) : $(df -h / | awk 'NR==2 {print $3" terpakai dari "$2" ("$5")"}')"
echo "--- Layanan SiPusta ---"
for url in "Backend|http://localhost:5000/api/health" "Frontend|http://localhost:8080/"; do
  name=${url%%|*}; target=${url##*|}
  start=$(date +%s%3N)
  code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 3 "$target")
  ms=$(( $(date +%s%3N) - start ))
  [ "$code" = "200" ] && st="UP" || st="DOWN"
  echo "$name: $st (HTTP $code, ${ms} ms)"
done
