import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import './i18n'
import { setupDevAuth } from './lib/dev-auth'
import { applyAppearance, getInitialCustomPalette, getInitialPalette } from './hooks/useTheme'
import App from './App.tsx'

setupDevAuth()

const storedTheme = localStorage.getItem("admin_theme")
const initialTheme =
  storedTheme === "light" || storedTheme === "dark"
    ? storedTheme
    : typeof window.matchMedia === "function" &&
        window.matchMedia("(prefers-color-scheme: dark)").matches
      ? "dark"
      : "light"
applyAppearance(initialTheme, getInitialPalette(), getInitialCustomPalette())

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
