import { useId, useMemo, useRef, useState } from 'react'
import { IconClose } from './Icons'

const MAX_RESULTS = 8

// Fara diacritice si fara majuscule, ca "brasov" sa gaseasca "Brașov"
const plain = (s) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()

/*
 * Cautare de judete: scrii cateva litere, alegi din lista (click sau sageti + Enter) si judetul se alege pe harta.
 *  counties: lista numelor; counts: { judet: nr. evenimente } (afisat in lista); selected: judetul ales acum
 *  onSelect(nume)
 */
export function CountySearch({ counties, counts, selected, onSelect }) {
    const [query, setQuery] = useState('')
    const [open, setOpen] = useState(false)
    const [active, setActive] = useState(0)
    const inputRef = useRef(null)
    const listId = useId()

    const results = useMemo(() => {
        const q = plain(query.trim())
        if (!q) return []
        const starts = []
        const contains = []
        for (const name of counties) {
            const p = plain(name)
            if (p.startsWith(q)) starts.push(name)
            else if (p.includes(q)) contains.push(name)
        }
        return [...starts.sort((a, b) => a.localeCompare(b, 'ro')), ...contains.sort((a, b) => a.localeCompare(b, 'ro'))].slice(0, MAX_RESULTS)
    }, [query, counties])

    const choose = (name) => {
        onSelect(name)
        setQuery('')
        setOpen(false)
        inputRef.current?.blur()
    }

    const onKeyDown = (e) => {
        if (e.key === 'ArrowDown') {
            e.preventDefault()
            setOpen(true)
            setActive((a) => Math.min(a + 1, results.length - 1))
        } else if (e.key === 'ArrowUp') {
            e.preventDefault()
            setActive((a) => Math.max(a - 1, 0))
        } else if (e.key === 'Enter') {
            e.preventDefault()
            if (results[active]) choose(results[active])
        } else if (e.key === 'Escape') {
            setQuery('')
            setOpen(false)
        }
    }

    const showList = open && query.trim() !== ''

    return (
        <div className="county-search">
            <input
                ref={inputRef}
                type="search"
                role="combobox"
                aria-expanded={showList}
                aria-controls={listId}
                aria-autocomplete="list"
                aria-activedescendant={showList && results[active] ? `${listId}-${active}` : undefined}
                aria-label="Caută un județ"
                placeholder={selected ? `Județ: ${selected}` : 'Caută un județ…'}
                value={query}
                autoComplete="off"
                onChange={(e) => {
                    setQuery(e.target.value)
                    setActive(0)
                    setOpen(true)
                }}
                onFocus={() => setOpen(true)}
                onBlur={() => setOpen(false)}
                onKeyDown={onKeyDown}
            />
            {selected && !query && (
                <button type="button" className="cs-clear" aria-label={`Renunță la județul ${selected}`} title="Renunță la județ" onClick={() => onSelect(null)}>
                    <IconClose />
                </button>
            )}
            {showList && (
                <ul id={listId} role="listbox" className="cs-list">
                    {results.length === 0 && <li className="cs-empty">Niciun județ găsit</li>}
                    {results.map((name, i) => (
                        <li
                            key={name}
                            id={`${listId}-${i}`}
                            role="option"
                            aria-selected={i === active}
                            className={i === active ? 'active' : ''}
                            // mouseDown, nu click: altfel onBlur inchide lista inainte ca alegerea sa se inregistreze
                            onMouseDown={(e) => {
                                e.preventDefault()
                                choose(name)
                            }}
                            onMouseEnter={() => setActive(i)}
                        >
                            <span>{name}</span>
                            {counts[name] > 0 && <small>{counts[name]}</small>}
                        </li>
                    ))}
                </ul>
            )}
        </div>
    )
}
