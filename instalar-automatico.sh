#!/bin/bash
# Activa (o con "quitar", desactiva) la edición automática al conectar la tarjeta. Solo Linux.
set -e
AQUI="$(dirname "$(readlink -f "$0")")"
U="$HOME/.config/systemd/user"
if [ "$1" = quitar ]; then
    systemctl --user disable --now digicam-auto.path || true
    systemctl --user stop digicam-auto.service || true
    rm -f "$U"/digicam-auto.{path,service}
    systemctl --user daemon-reload
    echo "Automatización desactivada."
    exit
fi
mkdir -p "$U"
cat > "$U/digicam-auto.path" <<X
[Unit]
Description=Detecta la tarjeta de la cámara

[Path]
PathChanged=/media/$USER

[Install]
WantedBy=default.target
X
cat > "$U/digicam-auto.service" <<X
[Unit]
Description=Edita las fotos nuevas de la cámara y las sube a Drive
StartLimitIntervalSec=6h
StartLimitBurst=40

[Service]
Type=oneshot
WorkingDirectory="$AQUI"
ExecStart="$AQUI/.venv/bin/python" "$AQUI/automatico.py"
Nice=10
IOSchedulingClass=idle
TimeoutStartSec=infinity
Restart=on-failure
RestartSec=10min
X
sed -i "s|^WorkingDirectory=\"\(.*\)\"|WorkingDirectory=\1|" "$U/digicam-auto.service"
systemctl --user daemon-reload
systemctl --user enable --now digicam-auto.path
echo "Automatización activada."
