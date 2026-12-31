import { useEffect, useRef, useState } from 'react'
import { askChat } from '../api/chatApi'
import { IconChat, IconClose, IconSend } from './Icons'

// label = ce vede utilizatorul pe buton, q = intrebarea trimisa efectiv
const SUGGESTIONS = [
    { label: 'Iulie 2024', q: 'Ce incendii s-au produs în iulie 2024?' },
    { label: 'Cauze frecvente', q: 'Care sunt cele mai frecvente cauze ale incendiilor?' },
    { label: 'Pagube 2025', q: 'Ce pagube au produs incendiile din 2025?' },
    { label: 'Județul Tulcea', q: 'Incendii în județul Tulcea' },
]

export function ChatPanel({ onResults }) {
    const [messages, setMessages] = useState([
        { role: 'assistant', text: 'Întreabă-mă despre incendii, după lună, an sau județ.' },
    ])
    const [input, setInput] = useState('')
    const [loading, setLoading] = useState(false)
    const [open, setOpen] = useState(false) // inchis la pornire; mesajele se pastreaza si cand e inchis
    const bottomRef = useRef(null)

    useEffect(() => {
        bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
    }, [messages, loading])

    const send = async (text) => {
        const question = text.trim()
        if (!question || loading) return
        setMessages((m) => [...m, { role: 'user', text: question }])
        setInput('')
        setLoading(true)
        try {
            const { answer, events, focus } = await askChat(question)
            setMessages((m) => [...m, { role: 'assistant', text: answer }])
            onResults(events, focus)
        } catch (err) {
            console.error(err)
            setMessages((m) => [
                ...m,
                { role: 'assistant', text: 'Nu am putut obține un răspuns. Încearcă din nou.', error: true },
            ])
        } finally {
            setLoading(false)
        }
    }

    const onSubmit = (e) => {
        e.preventDefault()
        send(input)
    }

    return (
        <div className="chat-widget">
        <section className="chat" aria-label="Asistent" hidden={!open}>
            <header className="chat-head">
                <strong>Întreabă despre incendii</strong>
                <button type="button" className="chat-close" aria-label="Închide chat-ul" title="Închide" onClick={() => setOpen(false)}>
                    <IconClose />
                </button>
            </header>
            <div className="chat-messages" aria-live="polite">
                {messages.map((m, i) => (
                    <div key={i} className={`chat-msg ${m.role}${m.error ? ' error' : ''}`}>
                        {m.text}
                    </div>
                ))}
                {loading && (
                    <div className="chat-msg assistant typing" role="status">
                        <span className="dots" aria-hidden="true"><i /><i /><i /></span>
                        Caut în articole…
                    </div>
                )}
                {messages.length === 1 && (
                    <div className="chat-suggestions">
                        {SUGGESTIONS.map((s) => (
                            <button key={s.label} type="button" title={s.q} onClick={() => send(s.q)}>
                                {s.label}
                            </button>
                        ))}
                    </div>
                )}
                <div ref={bottomRef} />
            </div>
            <form className="chat-form" onSubmit={onSubmit}>
                <input
                    value={input}
                    onChange={(e) => setInput(e.target.value)}
                    placeholder="Scrie o întrebare…"
                    disabled={loading}
                />
                <button type="submit" disabled={loading || !input.trim()} aria-label="Trimite întrebarea" title="Trimite">
                    <IconSend />
                </button>
            </form>
        </section>
        {!open && (
            <button type="button" className="chat-fab" onClick={() => setOpen(true)}>
                <IconChat /> Întreabă
            </button>
        )}
        </div>
    )
}
