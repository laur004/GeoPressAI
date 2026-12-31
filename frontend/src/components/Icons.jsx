// Iconite SVG simple (mostenesc culoarea textului), in locul caracterelor emoji
const base = {
    width: 16,
    height: 16,
    viewBox: '0 0 24 24',
    fill: 'currentColor',
    'aria-hidden': true,
    focusable: false,
}

export const IconPlay = () => (
    <svg {...base}><path d="M8 5.5v13a1 1 0 0 0 1.5.86l10.5-6.5a1 1 0 0 0 0-1.72L9.5 4.64A1 1 0 0 0 8 5.5Z" /></svg>
)
export const IconPause = () => (
    <svg {...base}><rect x="6" y="5" width="4" height="14" rx="1" /><rect x="14" y="5" width="4" height="14" rx="1" /></svg>
)
export const IconStop = () => (
    <svg {...base}><rect x="6" y="6" width="12" height="12" rx="2" /></svg>
)
export const IconPrev = () => (
    <svg {...base}><rect x="5" y="5" width="2.6" height="14" rx="1" /><path d="M19 6.2v11.6a1 1 0 0 1-1.6.8l-8-5.8a1 1 0 0 1 0-1.6l8-5.8A1 1 0 0 1 19 6.2Z" /></svg>
)
export const IconNext = () => (
    <svg {...base}><rect x="16.4" y="5" width="2.6" height="14" rx="1" /><path d="M5 6.2v11.6a1 1 0 0 0 1.6.8l8-5.8a1 1 0 0 0 0-1.6l-8-5.8A1 1 0 0 0 5 6.2Z" /></svg>
)
export const IconBack = () => (
    <svg {...base}><path d="M14.7 6.3a1 1 0 0 1 0 1.4L10.4 12l4.3 4.3a1 1 0 1 1-1.4 1.4l-5-5a1 1 0 0 1 0-1.4l5-5a1 1 0 0 1 1.4 0Z" /></svg>
)
export const IconForward = () => (
    <svg {...base}><path d="M9.3 17.7a1 1 0 0 1 0-1.4l4.3-4.3-4.3-4.3a1 1 0 0 1 1.4-1.4l5 5a1 1 0 0 1 0 1.4l-5 5a1 1 0 0 1-1.4 0Z" /></svg>
)
export const IconRewind = () => (
    <svg {...base}><path d="M11.5 6.6v10.8a.8.8 0 0 1-1.3.6l-6-5.4a.8.8 0 0 1 0-1.2l6-5.4a.8.8 0 0 1 1.3.6Z" /><path d="M20 6.6v10.8a.8.8 0 0 1-1.3.6l-6-5.4a.8.8 0 0 1 0-1.2l6-5.4a.8.8 0 0 1 1.3.6Z" /></svg>
)
export const IconFast = () => (
    <svg {...base}><path d="M12.5 6.6v10.8a.8.8 0 0 0 1.3.6l6-5.4a.8.8 0 0 0 0-1.2l-6-5.4a.8.8 0 0 0-1.3.6Z" /><path d="M4 6.6v10.8a.8.8 0 0 0 1.3.6l6-5.4a.8.8 0 0 0 0-1.2l-6-5.4A.8.8 0 0 0 4 6.6Z" /></svg>
)
export const IconSend = () => (
    <svg {...base}><path d="M3.4 20.4 21 12 3.4 3.6a.7.7 0 0 0-1 .8L4.2 11l8.3 1-8.3 1-1.8 6.6a.7.7 0 0 0 1 .8Z" /></svg>
)
export const IconChevron = ({ open }) => (
    <svg {...base} style={{ transform: open ? 'rotate(180deg)' : 'none', transition: 'transform .15s' }}>
        <path d="M6.3 9.3a1 1 0 0 1 1.4 0l4.3 4.3 4.3-4.3a1 1 0 1 1 1.4 1.4l-5 5a1 1 0 0 1-1.4 0l-5-5a1 1 0 0 1 0-1.4Z" />
    </svg>
)
export const IconChat = () => (
    <svg {...base}><path d="M5 4h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-6.2l-4.5 3.6a.7.7 0 0 1-1.1-.55V17H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Z" /></svg>
)
export const IconClose = () => (
    <svg {...base}><path d="M6.3 6.3a1 1 0 0 1 1.4 0L12 10.6l4.3-4.3a1 1 0 1 1 1.4 1.4L13.4 12l4.3 4.3a1 1 0 0 1-1.4 1.4L12 13.4l-4.3 4.3a1 1 0 0 1-1.4-1.4l4.3-4.3-4.3-4.3a1 1 0 0 1 0-1.4Z" /></svg>
)
export const IconCalendar = () => (
    <svg {...base}><path d="M7 2.5a1 1 0 0 1 1 1V5h8V3.5a1 1 0 1 1 2 0V5h.5A2.5 2.5 0 0 1 21 7.5v11a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 18.5v-11A2.5 2.5 0 0 1 5.5 5H6V3.5a1 1 0 0 1 1-1ZM5 10v8.5a.5.5 0 0 0 .5.5h13a.5.5 0 0 0 .5-.5V10H5Z" /></svg>
)
export const IconSun = () => (
    <svg {...base}><circle cx="12" cy="12" r="4.2" /><path d="M12 2.5a1 1 0 0 1 1 1V5a1 1 0 1 1-2 0V3.5a1 1 0 0 1 1-1Zm0 16.5a1 1 0 0 1 1 1v1.5a1 1 0 1 1-2 0V20a1 1 0 0 1 1-1ZM2.5 12a1 1 0 0 1 1-1H5a1 1 0 1 1 0 2H3.5a1 1 0 0 1-1-1Zm16.5 0a1 1 0 0 1 1-1h1.5a1 1 0 1 1 0 2H20a1 1 0 0 1-1-1ZM5.3 5.3a1 1 0 0 1 1.4 0l1 1a1 1 0 0 1-1.4 1.4l-1-1a1 1 0 0 1 0-1.4Zm11 11a1 1 0 0 1 1.4 0l1 1a1 1 0 0 1-1.4 1.4l-1-1a1 1 0 0 1 0-1.4Zm1.4-11a1 1 0 0 1 0 1.4l-1 1a1 1 0 1 1-1.4-1.4l1-1a1 1 0 0 1 1.4 0Zm-11 11a1 1 0 0 1 0 1.4l-1 1a1 1 0 0 1-1.4-1.4l1-1a1 1 0 0 1 1.4 0Z" /></svg>
)
export const IconMoon = () => (
    <svg {...base}><path d="M20.5 14.6A8.5 8.5 0 0 1 9.4 3.5a.7.7 0 0 0-.9-.9A9.5 9.5 0 1 0 21.4 15.5a.7.7 0 0 0-.9-.9Z" /></svg>
)
export const IconMenu = () => (
    <svg {...base}><rect x="4" y="6" width="16" height="2.4" rx="1.2" /><rect x="4" y="10.8" width="16" height="2.4" rx="1.2" /><rect x="4" y="15.6" width="16" height="2.4" rx="1.2" /></svg>
)
