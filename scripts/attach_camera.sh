#!/usr/bin/env bash
# Collega la webcam USB a WSL tramite usbipd-win.
# Da eseguire direttamente dal terminale WSL.
#
# Nota: "attach" non richiede privilegi di amministratore, "bind" sì.
# Il bind è persistente (sopravvive a riavvii e scollegamenti), quindi va
# fatto una sola volta da un terminale Windows avviato come Amministratore:
#     usbipd bind --hardware-id <HARDWARE_ID>

set -euo pipefail

usage() {
    echo "Uso: $0 <HARDWARE_ID>" >&2
    echo "  HARDWARE_ID nel formato VID:PID (es. 04a9:32d9), come appare in 'usbipd.exe list'" >&2
}

HARDWARE_ID="${1:-}"

if [[ -z "$HARDWARE_ID" ]]; then
    usage
    exit 1
fi

USBIPD="usbipd.exe"

if ! command -v "$USBIPD" >/dev/null 2>&1; then
    echo "Errore: usbipd.exe non trovato. Installalo su Windows con: winget install usbipd" >&2
    exit 1
fi

# Riga del dispositivo nella sezione "Connected" di "usbipd list"
device_line=$("$USBIPD" list 2>/dev/null | tr -d '\r' | awk -v id="$HARDWARE_ID" '
    /^Connected:/ { connected = 1; next }
    /^Persisted:/ { connected = 0 }
    connected && $2 == id { print; exit }
')

if [[ -z "$device_line" ]]; then
    echo "Errore: dispositivo $HARDWARE_ID non collegato. Controlla il cavo USB." >&2
    exit 1
fi

if [[ "$device_line" == *"Attached"* ]]; then
    echo "Il dispositivo $HARDWARE_ID è già collegato a WSL."
    exit 0
fi

if [[ "$device_line" == *"Not shared"* ]]; then
    echo "Errore: il dispositivo $HARDWARE_ID non è condiviso (manca il bind)." >&2
    echo "Esegui una sola volta da un terminale Windows come Amministratore:" >&2
    echo "    usbipd bind --hardware-id $HARDWARE_ID" >&2
    exit 1
fi

echo "Attach del dispositivo $HARDWARE_ID a WSL..."
"$USBIPD" attach --wsl --hardware-id "$HARDWARE_ID"

echo "Fatto: dispositivo $HARDWARE_ID collegato a WSL."
