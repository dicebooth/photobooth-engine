import { useEffect, useState } from 'react'
import { onIdTokenChanged, User } from 'firebase/auth'
import { api, EventItem, logout } from './api'
import { initFirebase } from './services/firebase'
import { useEngineState } from './useEngineState'
import { Header } from './components/Header'
import { Preview } from './components/Preview'
import { ActionPanel } from './components/ActionPanel'
import { Gallery } from './components/Gallery'
import { LoginScreen } from './components/LoginScreen'
import { EventsScreen } from './components/EventsScreen'

export default function App() {
  const [user, setUser] = useState<User | null>(null)
  const [idToken, setIdToken] = useState<string | null>(null)
  const [isChecking, setIsChecking] = useState(true)
  const [initError, setInitError] = useState<string | null>(null)
  const [pickingEvent, setPickingEvent] = useState(false)
  const [galleryOpen, setGalleryOpen] = useState(false)

  useEffect(() => {
    let active = true
    let unsubscribe: (() => void) | undefined

    initFirebase()
      .then((auth) => {
        if (!active) return
        unsubscribe = onIdTokenChanged(auth, async (nextUser) => {
          if (!active) return
          setUser(nextUser)
          if (nextUser) {
            const token = await nextUser.getIdToken()
            if (active) setIdToken(token)
          } else {
            setIdToken(null)
            setPickingEvent(false)
            setGalleryOpen(false)
          }
          if (active) setIsChecking(false)
        })
      })
      .catch((err) => {
        if (!active) return
        setInitError(err instanceof Error ? err.message : 'Errore inizializzazione Firebase')
        setIsChecking(false)
      })

    return () => {
      active = false
      unsubscribe?.()
    }
  }, [])

  const { state, connection } = useEngineState(idToken)

  if (isChecking) {
    return (
      <div className="auth-screen">
        <span className="spinner" aria-hidden="true" />
        <p className="muted">Caricamento...</p>
      </div>
    )
  }

  if (initError) {
    return (
      <div className="auth-screen">
        <h1>Photobooth</h1>
        <p className="panel-error">{initError}</p>
      </div>
    )
  }

  if (!user || !idToken || connection === 'unauthorized') {
    return <LoginScreen />
  }

  const activeEvent = state?.event ?? null

  if (pickingEvent || (state && !activeEvent)) {
    return (
      <EventsScreen
        activeEventId={activeEvent?.id}
        userEmail={user.email}
        onCancel={activeEvent ? () => setPickingEvent(false) : undefined}
        onSelect={async (event: EventItem) => {
          await api.selectEvent(event)
          setPickingEvent(false)
        }}
      />
    )
  }

  return (
    <div className="app">
      <Header
        state={state}
        connection={connection}
        onOpenGallery={() => setGalleryOpen(true)}
        onSwitchEvent={() => setPickingEvent(true)}
        onLogout={() => void logout()}
      />
      <main className="main">
        <Preview state={state} token={idToken} />
        <p className="status" aria-live="polite">
          {connection === 'offline' ? 'Connessione persa, riprovo...' : state?.status ?? 'Connessione...'}
        </p>
      </main>
      {state && <ActionPanel state={state} disabled={connection !== 'online'} />}
      {galleryOpen && state && (
        <Gallery token={idToken} limits={state.copies} refreshKey={state.version} onClose={() => setGalleryOpen(false)} />
      )}
    </div>
  )
}
