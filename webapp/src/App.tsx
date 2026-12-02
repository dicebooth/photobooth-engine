import { useEffect, useState } from 'react'
import { onIdTokenChanged, User } from 'firebase/auth'
import { api, EventItem, logout } from './api'
import { auth } from './services/firebase'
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
  const [pickingEvent, setPickingEvent] = useState(false)
  const [galleryOpen, setGalleryOpen] = useState(false)

  useEffect(() => {
    const unsubscribe = onIdTokenChanged(auth, async (nextUser) => {
      setUser(nextUser)
      if (nextUser) {
        const token = await nextUser.getIdToken()
        setIdToken(token)
      } else {
        setIdToken(null)
        setPickingEvent(false)
        setGalleryOpen(false)
      }
      setIsChecking(false)
    })
    return unsubscribe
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
