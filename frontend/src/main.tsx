import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <div style={{ padding: '2rem', color: '#fff' }}>GlucoVision — scaffold ready</div>
  </StrictMode>,
)
