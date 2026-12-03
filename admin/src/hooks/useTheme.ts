import { useEffect, useState } from "react"

export type Theme = "light" | "dark"
export const PALETTES = ["hala", "ocean", "forest", "berry", "sunset"] as const
export type Palette = (typeof PALETTES)[number] | "custom"

export interface CustomPalette {
  name: string
  primary: string
  secondary: string
  accent: string
  highlight: string
  sidebar: string
}

const THEME_STORAGE_KEY = "admin_theme"
const PALETTE_STORAGE_KEY = "admin_palette"
const CUSTOM_PALETTE_STORAGE_KEY = "admin_custom_palette"
const CUSTOM_COLOR_KEYS = ["primary", "secondary", "accent", "highlight", "sidebar"] as const

export const DEFAULT_CUSTOM_PALETTE: CustomPalette = {
  name: "",
  primary: "#6c8ebf",
  secondary: "#7fb7b0",
  accent: "#e4dfef",
  highlight: "#b4a7d6",
  sidebar: "#2f3e4e",
}

function getInitialTheme(): Theme {
  const stored = localStorage.getItem(THEME_STORAGE_KEY)
  if (stored === "light" || stored === "dark") return stored
  if (typeof window.matchMedia === "function") {
    return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"
  }
  return "light"
}

function isHexColor(value: unknown): value is string {
  return typeof value === "string" && /^#[\da-f]{6}$/i.test(value)
}

function isCustomPalette(value: unknown): value is CustomPalette {
  if (!value || typeof value !== "object") return false
  const candidate = value as Record<string, unknown>
  return (
    typeof candidate.name === "string" &&
    candidate.name.trim().length > 0 &&
    CUSTOM_COLOR_KEYS.every((key) => isHexColor(candidate[key]))
  )
}

export function getInitialCustomPalette(): CustomPalette | null {
  try {
    const stored = localStorage.getItem(CUSTOM_PALETTE_STORAGE_KEY)
    if (!stored) return null
    const parsed: unknown = JSON.parse(stored)
    return isCustomPalette(parsed) ? parsed : null
  } catch {
    return null
  }
}

export function getInitialPalette(): Palette {
  const stored = localStorage.getItem(PALETTE_STORAGE_KEY)
  if (PALETTES.includes(stored as (typeof PALETTES)[number])) {
    return stored as (typeof PALETTES)[number]
  }
  if (stored === "custom" && getInitialCustomPalette()) return "custom"
  return "hala"
}

function relativeLuminance(color: string): number {
  const channels = [1, 3, 5].map((start) => {
    const channel = Number.parseInt(color.slice(start, start + 2), 16) / 255
    return channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4
  })
  return channels[0] * 0.2126 + channels[1] * 0.7152 + channels[2] * 0.0722
}

function contrastRatio(first: number, second: number): number {
  const lighter = Math.max(first, second)
  const darker = Math.min(first, second)
  return (lighter + 0.05) / (darker + 0.05)
}

function getReadableForeground(background: string): string {
  const light = "#eef2f6"
  const dark = "#2f3e4e"
  const luminance = relativeLuminance(background)
  return contrastRatio(luminance, relativeLuminance(light)) >=
    contrastRatio(luminance, relativeLuminance(dark))
    ? light
    : dark
}

export function getCustomPaletteCssVars(
  palette: CustomPalette
): Record<string, string> {
  return {
    "--palette-primary": palette.primary,
    "--palette-primary-foreground": getReadableForeground(palette.primary),
    "--palette-secondary": palette.secondary,
    "--palette-secondary-foreground": getReadableForeground(palette.secondary),
    "--palette-accent": palette.accent,
    "--palette-accent-foreground": getReadableForeground(palette.accent),
    "--palette-highlight": palette.highlight,
    "--palette-sidebar": palette.sidebar,
    "--palette-sidebar-foreground": getReadableForeground(palette.sidebar),
  }
}

export function applyAppearance(
  theme: Theme,
  palette: Palette,
  customPalette: CustomPalette | null
) {
  const root = document.documentElement
  root.classList.toggle("dark", theme === "dark")
  root.dataset.palette = palette

  for (const key of Object.keys(getCustomPaletteCssVars(DEFAULT_CUSTOM_PALETTE))) {
    root.style.removeProperty(key)
  }

  if (palette === "custom" && customPalette) {
    for (const [key, value] of Object.entries(getCustomPaletteCssVars(customPalette))) {
      root.style.setProperty(key, value)
    }
  }

  const favicon = document.querySelector<HTMLLinkElement>('link[rel="icon"]')
  if (favicon) {
    const primary = getComputedStyle(root).getPropertyValue("--primary").trim()
    const svg = `
      <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 400" width="400" height="400">
        <g fill="none" stroke="${primary}" stroke-width="30" stroke-linecap="round" stroke-linejoin="round">
          <line transform="translate(0 -12)" x1="200" y1="70" x2="200" y2="142" />
          <g transform="translate(8.5 -8.5) translate(200 200) rotate(45)"><path d="M -22 -136 L -22 -72 A 22 22 0 0 0 22 -72 L 22 -136" /></g>
          <line transform="translate(12 0)" x1="258" y1="200" x2="330" y2="200" />
          <g transform="translate(8.5 8.5) translate(200 200) rotate(135)"><path d="M -22 -136 L -22 -72 A 22 22 0 0 0 22 -72 L 22 -136" /></g>
          <line transform="translate(0 12)" x1="200" y1="258" x2="200" y2="330" />
          <g transform="translate(-8.5 8.5) translate(200 200) rotate(225)"><path d="M -22 -136 L -22 -72 A 22 22 0 0 0 22 -72 L 22 -136" /></g>
          <line transform="translate(-12 0)" x1="70" y1="200" x2="142" y2="200" />
          <g transform="translate(-8.5 -8.5) translate(200 200) rotate(315)"><path d="M -22 -136 L -22 -72 A 22 22 0 0 0 22 -72 L 22 -136" /></g>
        </g>
      </svg>
    `
    favicon.href = `data:image/svg+xml,${encodeURIComponent(svg)}`
  }
}

export function useTheme() {
  const [theme, setTheme] = useState<Theme>(getInitialTheme)
  const [palette, setPalette] = useState<Palette>(getInitialPalette)
  const [customPalette, setCustomPalette] = useState<CustomPalette | null>(
    getInitialCustomPalette
  )

  useEffect(() => {
    applyAppearance(theme, palette, customPalette)
    localStorage.setItem(THEME_STORAGE_KEY, theme)
    localStorage.setItem(PALETTE_STORAGE_KEY, palette)
    if (customPalette) {
      localStorage.setItem(CUSTOM_PALETTE_STORAGE_KEY, JSON.stringify(customPalette))
    }
  }, [theme, palette, customPalette])

  return {
    theme,
    isDark: theme === "dark",
    setTheme,
    palette,
    setPalette,
    customPalette,
    setCustomPalette,
  }
}
