import { useEffect, useRef, useState } from 'react'
import { api, EventItem, logout } from '../api'

type EventStatus = 'upcoming' | 'ongoing' | 'ended'

const parseTimestamp = (value?: string | null): number | null => {
  if (!value) return null
  const ms = new Date(value).getTime()
  return Number.isNaN(ms) ? null : ms
}

const getEventStatus = (event: EventItem, now: number): EventStatus | null => {
  const start = parseTimestamp(event.start_time)
  const end = parseTimestamp(event.end_time)

  if (start !== null && start > now) return 'upcoming'
  if (end !== null && now > end) return 'ended'
  if (start !== null && start <= now && (end === null || now <= end)) return 'ongoing'
  return null
}

const formatDate = (value?: string | null): string | null => {
  if (!value) return null
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? null : date.toLocaleDateString()
}

const STATUS_LABELS: Record<EventStatus, string> = {
  upcoming: 'In arrivo',
  ongoing: 'In corso',
  ended: 'Terminato',
}

interface Props {
  activeEventId?: string | null
  userEmail?: string | null
  onSelect: (event: EventItem) => Promise<void>
  onCancel?: () => void
}

export function EventsScreen({ activeEventId, userEmail, onSelect, onCancel }: Props) {
  const [now] = useState(() => Date.now())
  const [events, setEvents] = useState<EventItem[]>([])
  const [loading, setLoading] = useState(true)
  const [selectingId, setSelectingId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const onSelectRef = useRef(onSelect)
  onSelectRef.current = onSelect

  useEffect(() => {
    let active = true
    api
      .userEvents()
      .then((data) => {
        if (!active) return
        setEvents(data)
        if (!activeEventId && data.length === 1) {
          setSelectingId(data[0].id)
          onSelectRef.current(data[0]).catch((err) => {
            if (!active) return
            setError(err instanceof Error ? err.message : 'Errore nella selezione evento.')
            setSelectingId(null)
          })
        }
      })
      .catch(() => {
        if (active) setError('Impossibile caricare gli eventi.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [activeEventId])

  const handleSelect = async (event: EventItem) => {
    setSelectingId(event.id)
    setError(null)
    try {
      await onSelect(event)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Errore nella selezione evento.')
      setSelectingId(null)
    }
  }

  return (
    <div className="events-screen">
      <header className="events-header">
        <div>
          <h1>I tuoi eventi</h1>
          {userEmail && <p className="muted events-subtitle">{userEmail}</p>}
        </div>
        <div className="events-actions">
          {onCancel && (
            <button type="button" className="btn-compact" onClick={onCancel}>
              Indietro
            </button>
          )}
          <button type="button" className="btn-compact" onClick={() => void logout()}>
            Esci
          </button>
        </div>
      </header>

      <main className="events-body">
        {loading && <p className="muted center">Caricamento eventi...</p>}
        {!loading && error && <p className="panel-error">{error}</p>}
        {!loading && !error && events.length === 0 && (
          <p className="muted center">Nessun evento disponibile per questo account.</p>
        )}

        {!loading && events.length > 0 && (
          <ul className="events-list">
            {events.map((event) => {
              const startDate = formatDate(event.start_time)
              const endDate = formatDate(event.end_time)
              const dateRange =
                startDate && endDate && startDate !== endDate ? `${startDate} - ${endDate}` : startDate || endDate
              const meta = [event.city, dateRange].filter(Boolean).join(' · ')
              const status = getEventStatus(event, now)
              const isCurrent = event.id === activeEventId

              return (
                <li key={event.id}>
                  <button
                    type="button"
                    className={`event-card ${isCurrent ? 'event-card-active' : ''}`}
                    disabled={selectingId !== null}
                    onClick={() => void handleSelect(event)}
                  >
                    <div className="event-card-info">
                      <span className="event-name">{event.name}</span>
                      {meta && <span className="event-meta">{meta}</span>}
                    </div>
                    <div className="event-card-right">
                      {status && (
                        <span className={`event-status-chip event-status-${status}`}>
                          {STATUS_LABELS[status]}
                        </span>
                      )}
                      <span className="event-arrow" aria-hidden="true">
                        {selectingId === event.id ? '…' : '→'}
                      </span>
                    </div>
                  </button>
                </li>
              )
            })}
          </ul>
        )}
      </main>
    </div>
  )
}
