import { useEffect, useRef, useState } from 'react'
import { IconCamera, IconTrash, IconX, IconShield } from './Icons.jsx'

// Profile photo + name of the logged-in user. The photo is resized in the browser and kept
// only on this computer (localStorage, per account); it is never sent to the backend.
function readStore(key, fallback) {
  try { return localStorage.getItem(key) ?? fallback } catch { return fallback }
}
function writeStore(key, value) {
  try { value == null ? localStorage.removeItem(key) : localStorage.setItem(key, value) } catch { /* storage unavailable */ }
}

function resizeImage(file, size = 160) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onerror = reject
    reader.onload = () => {
      const img = new Image()
      img.onerror = reject
      img.onload = () => {
        const c = document.createElement('canvas')
        c.width = c.height = size
        const s = Math.min(img.width, img.height)
        c.getContext('2d').drawImage(img, (img.width - s) / 2, (img.height - s) / 2, s, s, 0, 0, size, size)
        resolve(c.toDataURL('image/jpeg', 0.85))
      }
      img.src = reader.result
    }
    reader.readAsDataURL(file)
  })
}

export const initials = (name) => name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join('') || '?'

export default function Profile({ user, notify, onLogout, onVerify }) {
  const key = `fq_avatar_${user.email}`
  const [photo, setPhoto] = useState(() => readStore(key, null))
  const [menu, setMenu] = useState(false)
  const fileRef = useRef(null)
  const boxRef = useRef(null)

  useEffect(() => {
    const close = (e) => { if (boxRef.current && !boxRef.current.contains(e.target)) setMenu(false) }
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [])

  const choose = async (e) => {
    const f = e.target.files?.[0]
    e.target.value = ''
    if (!f) return
    if (!f.type.startsWith('image/')) { notify('Please choose an image file (JPG or PNG).', 'bad'); return }
    try {
      const data = await resizeImage(f)
      setPhoto(data); writeStore(key, data); notify('Profile photo updated.')
    } catch { notify('Could not read that image.', 'bad') }
    setMenu(false)
  }
  const removePhoto = () => { setPhoto(null); writeStore(key, null); setMenu(false); notify('Profile photo removed.') }

  return (
    <div className="profile" ref={boxRef}>
      <button className="avatar" onClick={() => setMenu((m) => !m)} title="Account">
        {photo ? <img src={photo} alt="Profile" /> : <span>{initials(user.name)}</span>}
        <span className="avatar-cam"><IconCamera size={12} /></span>
      </button>
      <div className="profile-name" onClick={() => setMenu((m) => !m)}>{user.name}</div>
      <input ref={fileRef} type="file" accept="image/*" hidden onChange={choose} />
      {menu && (
        <div className="menu pop">
          <div className="menu-user">
            <b>{user.name}</b>
            <span>{user.email}</span>
            <span>{[user.city, user.state, user.country].filter(Boolean).join(', ')}</span>
          </div>
          <button onClick={() => fileRef.current?.click()}><IconCamera size={16} /> {photo ? 'Change photo' : 'Upload photo'}</button>
          {photo && <button onClick={removePhoto}><IconTrash size={16} /> Remove photo</button>}
          <button onClick={() => { setMenu(false); onVerify() }}><IconShield size={16} /> Verify a report</button>
          <button className="menu-logout" onClick={() => { setMenu(false); onLogout() }}><IconX size={16} /> Log out</button>
          <div className="menu-note">Photo stays on this computer only.</div>
        </div>
      )}
    </div>
  )
}
