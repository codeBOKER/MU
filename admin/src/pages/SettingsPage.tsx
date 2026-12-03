import { useState, type CSSProperties, type FormEvent } from "react"
import {
  Check,
  Languages,
  LogOut,
  Mail,
  Moon,
  Palette as PaletteIcon,
  ShieldCheck,
  Sun,
  UserRound,
} from "lucide-react"
import { useTranslation } from "react-i18next"
import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { useAdminAuth, useAdminLogout } from "@/hooks/useAdminAuth"
import {
  DEFAULT_CUSTOM_PALETTE,
  PALETTES,
  getCustomPaletteCssVars,
  useTheme,
  type CustomPalette,
  type Palette,
} from "@/hooks/useTheme"
import { SUPPORTED_LOCALES } from "@/i18n"
import i18n from "@/i18n"
import { cn } from "@/lib/utils"
import { LogoLoader } from "@/components/shared/LogoLoader"

function AppearanceSettings() {
  const { t } = useTranslation()
  const {
    theme,
    setTheme,
    palette,
    setPalette,
    customPalette,
    setCustomPalette,
  } = useTheme()
  const [customDraft, setCustomDraft] = useState<CustomPalette>(
    () => customPalette ?? DEFAULT_CUSTOM_PALETTE
  )
  const paletteOptions: { id: Palette; label: string; custom?: CustomPalette }[] = [
    ...PALETTES.map((option) => ({
      id: option,
      label: t(`settings.palettes.${option}`),
    })),
    ...(customPalette
      ? [{ id: "custom" as const, label: customPalette.name, custom: customPalette }]
      : []),
  ]
  const customColorFields = ["primary", "secondary", "accent", "highlight", "sidebar"] as const

  const saveCustomPalette = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const nextPalette = { ...customDraft, name: customDraft.name.trim() }
    if (!nextPalette.name) return
    setCustomPalette(nextPalette)
    setPalette("custom")
  }

  return (
    <Card>
      <CardHeader className="flex flex-row items-start gap-3 space-y-0">
        <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-brand/15 text-foreground">
          <PaletteIcon className="size-4" aria-hidden="true" />
        </span>
        <div className="space-y-1">
          <CardTitle className="text-base">{t("settings.appearance")}</CardTitle>
          <CardDescription>{t("settings.appearanceDescription")}</CardDescription>
        </div>
      </CardHeader>
      <CardContent className="space-y-5">
        <div className="space-y-2">
          <p className="text-sm font-medium">{t("settings.palette")}</p>
          <div
            role="group"
            aria-label={t("settings.palette")}
            className="grid gap-2 sm:grid-cols-2"
          >
            {paletteOptions.map((option) => {
              const isSelected = palette === option.id

              return (
                <Button
                  key={option.id}
                  type="button"
                  variant="outline"
                  data-palette={option.id}
                  aria-pressed={isSelected}
                  onClick={() => setPalette(option.id)}
                  style={
                    option.custom
                      ? (getCustomPaletteCssVars(option.custom) as CSSProperties)
                      : undefined
                  }
                  className={cn(
                    "h-auto justify-start gap-3 px-3 py-3 text-start",
                    isSelected && "border-primary bg-primary/5 ring-1 ring-primary/30"
                  )}
                >
                  <span className="flex shrink-0 gap-1" aria-hidden="true">
                    <span className="size-3 rounded-full border border-border bg-primary" />
                    <span className="size-3 rounded-full border border-border bg-secondary" />
                    <span className="size-3 rounded-full border border-border bg-accent" />
                    <span className="size-3 rounded-full border border-border bg-highlight" />
                    <span className="size-3 rounded-full border border-border bg-sidebar" />
                  </span>
                  <span className="flex-1">{option.label}</span>
                  {isSelected && <Check className="size-4" aria-hidden="true" />}
                </Button>
              )
            })}
          </div>
        </div>

        <form onSubmit={saveCustomPalette} className="space-y-3 border-t border-border pt-4">
          <div className="space-y-1">
            <p className="text-sm font-medium">{t("settings.customPalette")}</p>
            <p className="text-sm text-muted-foreground">
              {t("settings.customPaletteDescription")}
            </p>
          </div>
          <label htmlFor="custom-palette-name" className="block space-y-1.5">
            <span className="text-sm font-medium">{t("settings.customPaletteName")}</span>
            <Input
              id="custom-palette-name"
              value={customDraft.name}
              onChange={(event) =>
                setCustomDraft((current) => ({ ...current, name: event.target.value }))
              }
              placeholder={t("settings.customPaletteNamePlaceholder")}
              maxLength={32}
              required
            />
          </label>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
            {customColorFields.map((field) => (
              <label key={field} className="flex items-center gap-2 rounded-md border border-border p-2">
                <Input
                  type="color"
                  aria-label={t(`settings.paletteColors.${field}`)}
                  value={customDraft[field]}
                  onChange={(event) =>
                    setCustomDraft((current) => ({
                      ...current,
                      [field]: event.target.value,
                    }))
                  }
                  className="h-8 w-10 cursor-pointer p-0.5"
                />
                <span className="text-xs font-medium">
                  {t(`settings.paletteColors.${field}`)}
                </span>
              </label>
            ))}
          </div>
          <Button type="submit">
            <PaletteIcon aria-hidden="true" />
            {t(customPalette ? "settings.updateCustomPalette" : "settings.addCustomPalette")}
          </Button>
        </form>

        <div className="space-y-2">
          <p className="text-sm font-medium">{t("settings.mode")}</p>
          <div
            role="group"
            aria-label={t("settings.mode")}
            className="flex flex-wrap gap-2"
          >
            <Button
              type="button"
              variant={theme === "light" ? "default" : "outline"}
              aria-pressed={theme === "light"}
              onClick={() => setTheme("light")}
              className={cn(
                theme === "light" && "bg-brand text-brand-foreground hover:bg-brand/90"
              )}
            >
              <Sun aria-hidden="true" />
              {t("settings.modeLight")}
            </Button>
            <Button
              type="button"
              variant={theme === "dark" ? "default" : "outline"}
              aria-pressed={theme === "dark"}
              onClick={() => setTheme("dark")}
              className={cn(
                theme === "dark" && "bg-brand text-brand-foreground hover:bg-brand/90"
              )}
            >
              <Moon aria-hidden="true" />
              {t("settings.modeDark")}
            </Button>
          </div>
        </div>
      </CardContent>
    </Card>
  )
}

function LanguageSettings() {
  const { t } = useTranslation()
  const selectedLocale = (i18n.resolvedLanguage ?? i18n.language).split("-")[0]
  const localeLabels = {
    en: "english",
    es: "spanish",
    ar: "arabic",
  } as const

  return (
    <Card>
      <CardHeader className="flex flex-row items-start gap-3 space-y-0">
        <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-brand/15 text-foreground">
          <Languages className="size-4" aria-hidden="true" />
        </span>
        <div className="space-y-1">
          <CardTitle className="text-base">{t("settings.language")}</CardTitle>
          <CardDescription>{t("settings.languageDescription")}</CardDescription>
        </div>
      </CardHeader>
      <CardContent>
        <div
          role="group"
          aria-label={t("settings.language")}
          className="flex flex-wrap gap-2"
        >
          {SUPPORTED_LOCALES.map((locale) => {
            const isSelected = selectedLocale === locale
            const label = t(`header.${localeLabels[locale]}`)

            return (
              <Button
                key={locale}
                type="button"
                variant={isSelected ? "default" : "outline"}
                aria-pressed={isSelected}
                onClick={() => i18n.changeLanguage(locale)}
                className={cn(
                  isSelected && "bg-brand text-brand-foreground hover:bg-brand/90"
                )}
              >
                {label}
              </Button>
            )
          })}
        </div>
      </CardContent>
    </Card>
  )
}

function AccountSettings() {
  const { t } = useTranslation()
  const { data: admin, isLoading, isError } = useAdminAuth()
  const logout = useAdminLogout()
  const initials = admin?.full_name
    ?.split(" ")
    .map((part) => part[0])
    .join("")
    .toUpperCase()
    .slice(0, 2)

  return (
    <Card>
      <CardHeader className="flex flex-row items-start gap-3 space-y-0">
        <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-muted text-foreground">
          <UserRound className="size-4" aria-hidden="true" />
        </span>
        <div className="space-y-1">
          <CardTitle className="text-base">{t("settings.account")}</CardTitle>
          <CardDescription>{t("settings.accountDescription")}</CardDescription>
        </div>
      </CardHeader>
      <CardContent>
        <div className="flex flex-col gap-5 sm:flex-row sm:items-center sm:justify-between">
          {isLoading ? (
            <LogoLoader label={t("common.loading")} />
          ) : isError || !admin ? (
            <p className="text-sm text-muted-foreground">
              {t("settings.accountUnavailable")}
            </p>
          ) : (
            <div className="flex min-w-0 items-center gap-3">
              <Avatar className="size-11">
                <AvatarFallback className="bg-brand text-brand-foreground text-sm font-semibold">
                  {initials || <UserRound className="size-4" />}
                </AvatarFallback>
              </Avatar>
              <div className="min-w-0 space-y-1">
                <p className="truncate font-medium text-foreground">
                  {admin.full_name}
                </p>
                <p className="flex min-w-0 items-center gap-1.5 truncate text-sm text-muted-foreground">
                  <Mail className="size-3.5 shrink-0" aria-hidden="true" />
                  <span className="truncate">{admin.email}</span>
                </p>
                <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
                  <ShieldCheck className="size-3.5" aria-hidden="true" />
                  <span>
                    {t("settings.role")}: {admin.role}
                  </span>
                </p>
              </div>
            </div>
          )}
          <Button
            type="button"
            variant="outline"
            onClick={logout}
            className="shrink-0 self-start text-destructive hover:bg-destructive/10 hover:text-destructive sm:self-center"
          >
            <LogOut className="size-4" aria-hidden="true" />
            {t("header.logout")}
          </Button>
        </div>
      </CardContent>
    </Card>
  )
}

export function SettingsPage() {
  const { t } = useTranslation()

  return (
    <div className="mx-auto w-full max-w-4xl space-y-6">
      <p className="text-sm text-muted-foreground">{t("settings.subtitle")}</p>
      <div className="grid gap-4">
        <AppearanceSettings />
        <LanguageSettings />
        <AccountSettings />
      </div>
    </div>
  )
}
