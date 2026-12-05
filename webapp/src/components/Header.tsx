import { Usb, Wifi } from 'lucide-react'
import { EngineState } from '../api'
import { Connection } from '../useEngineState'

interface Props {
  state: EngineState | null
  connection: Connection
  onOpenGallery: () => void
  onSwitchEvent: () => void
  onLogout: () => void
}

function CameraConnectionIcon({ mode }: { mode?: string }) {
  const isWifi = mode?.toLowerCase() === 'wifi'
  if (isWifi) {
    return <Wifi className="indicator-conn-icon" size={14} aria-label="Connessione Wi-Fi" />
  }
  return <Usb className="indicator-conn-icon" size={14} aria-label="Connessione USB" />
}

function Indicator({ label, ok, icon }: { label: string; ok: boolean | null; icon?: React.ReactNode }) {
  const cls = ok === null ? 'unknown' : ok ? 'ok' : 'ko'
  return (
    <span className={`indicator ${cls}`} title={`${label}: ${ok === null ? 'verifica...' : ok ? 'ok' : 'non disponibile'}`}>
      <span className="dot" />
      {label}
      {icon}
    </span>
  )
}

export function Header({ state, connection, onOpenGallery, onSwitchEvent, onLogout }: Props) {
  return (
    <header className="header">
      <button type="button" className="header-title header-event-btn" onClick={onSwitchEvent} title="Cambia evento">
        <span className={`live-dot ${connection}`} aria-label={connection === 'online' ? 'connesso' : 'non connesso'} />
        <h1>{state?.event_name || 'Photobooth'}</h1>
      </button>
      <div className="header-right">
        <Indicator
          label="Camera"
          ok={state?.hardware.camera ?? null}
          icon={<CameraConnectionIcon mode={state?.hardware.camera_connection} />}
        />
        <Indicator label="Stampa" ok={state?.hardware.printer ?? null} />
        <button className="icon-button" onClick={onOpenGallery} aria-label="Apri galleria scatti">
          <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
            <path
              fill="currentColor"
              d="M4 4h7v7H4V4zm9 0h7v7h-7V4zM4 13h7v7H4v-7zm9 0h7v7h-7v-7z"
              opacity="0.9"
            />
          </svg>
        </button>
        <button className="icon-button" onClick={onLogout} aria-label="Esci" title="Esci">
          <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
            <path
              fill="currentColor"
              d="M16 17v-3H9v-4h7V7l5 5-5 5M14 2a2 2 0 0 1 2 2v2h-2V4H5v16h9v-2h2v2a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9z"
            />
          </svg>
        </button>
      </div>
    </header>
  )
}
