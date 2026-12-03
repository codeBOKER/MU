import { useEffect, useState } from "react"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"
import { Plus, Trash2 } from "lucide-react"
import { useCreatePersona, useDeletePersona, usePersonas, useUpdatePersona } from "@/hooks/usePersonas"
import type { PersonaPayload } from "@/types/api"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { LogoLoader } from "@/components/shared/LogoLoader"

export function PersonaPage() {
  const { t } = useTranslation()
  const { data: personas, isLoading: personasLoading } = usePersonas()
  const createPersona = useCreatePersona()
  const deletePersona = useDeletePersona()
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [draft, setDraft] = useState<PersonaPayload | null>(null)
  const selected = personas?.find((persona) => persona.id === selectedId) ?? personas?.[0]
  const updatePersona = useUpdatePersona(selected?.id ?? "")

  useEffect(() => {
    if (!selectedId && personas?.length) setSelectedId(personas[0].id)
    if (selectedId && personas?.length && !personas.some((persona) => persona.id === selectedId)) {
      setSelectedId(personas[0].id)
    }
  }, [personas, selectedId])

  useEffect(() => setDraft(null), [selected?.id])

  const values = draft ?? (selected ? {
    name: selected.name,
    style_prompt: selected.style_prompt,
  } : null)
  const isDirty = Boolean(
    selected && values &&
    (values.name !== selected.name || values.style_prompt !== selected.style_prompt)
  )

  const save = async () => {
    if (!selected || !values) return
    try {
      await updatePersona.mutateAsync(values)
      setDraft(null)
      toast.success(t("personas.saved"))
    } catch {
      toast.error(t("personas.saveError"))
    }
  }

  const add = async () => {
    try {
      const created = await createPersona.mutateAsync({
        name: t("personas.newName"),
        style_prompt: "",
      })
      setSelectedId(created.id)
      toast.success(t("personas.created"))
    } catch {
      toast.error(t("personas.createError"))
    }
  }

  const remove = async () => {
    if (!selected || !personas || personas.length <= 1) return
    if (!window.confirm(t("personas.deleteConfirm", { name: selected.name }))) return
    try {
      await deletePersona.mutateAsync(selected.id)
      setSelectedId(null)
      toast.success(t("personas.deleted"))
    } catch {
      toast.error(t("personas.deleteError"))
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">{t("personas.title")}</h1>
          <p className="text-muted-foreground">{t("personas.subtitle")}</p>
        </div>
        <Button onClick={add} disabled={createPersona.isPending}>
          <Plus className="me-2 size-4" />{t("personas.create")}
        </Button>
      </div>

      {personasLoading ? (
        <LogoLoader label={t("common.loading")} />
      ) : !selected || !values ? (
        <p className="text-muted-foreground">{t("personas.empty")}</p>
      ) : (
        <div className="space-y-4">
          <nav aria-label={t("personas.title")} className="flex gap-2 overflow-x-auto pb-1">
            {personas?.map((persona) => (
              <button
                key={persona.id}
                type="button"
                onClick={() => setSelectedId(persona.id)}
                className={`min-w-40 rounded-lg border p-3 text-start text-sm transition-colors ${
                  persona.id === selected.id
                    ? "border-primary/50 bg-primary/10 text-foreground"
                    : "border-border bg-card text-muted-foreground hover:bg-muted/50"
                }`}
              >
                <span className="block truncate font-medium">{persona.name}</span>
              </button>
            ))}
          </nav>

          <Card>
            <CardHeader className="flex flex-row items-start justify-between gap-4">
              <div>
                <CardTitle>{t("personas.styleTitle")}</CardTitle>
                <CardDescription>{t("personas.styleDescription")}</CardDescription>
              </div>
              <div className="flex items-center gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={remove}
                  disabled={deletePersona.isPending || (personas?.length ?? 0) <= 1}
                  title={(personas?.length ?? 0) <= 1 ? t("personas.deleteLastHelp") : undefined}
                >
                  <Trash2 className="me-2 size-4" />{t("common.delete")}
                </Button>
                <Button onClick={save} disabled={!isDirty || updatePersona.isPending}>
                  {updatePersona.isPending ? t("common.saving") : t("common.save")}
                </Button>
              </div>
            </CardHeader>
            <CardContent className="space-y-4">
              {(personas?.length ?? 0) <= 1 && (
                <p className="text-xs text-muted-foreground">{t("personas.deleteLastHelp")}</p>
              )}
              <div className="space-y-2">
                <label htmlFor="persona-name" className="text-sm font-medium">{t("personas.name")}</label>
                <Input
                  id="persona-name"
                  value={values.name}
                  onChange={(event) => setDraft({ ...values, name: event.target.value })}
                />
              </div>
              <div className="space-y-2">
                <label htmlFor="persona-style" className="text-sm font-medium">{t("personas.stylePrompt")}</label>
                <Textarea
                  id="persona-style"
                  value={values.style_prompt}
                  onChange={(event) => setDraft({ ...values, style_prompt: event.target.value })}
                  className="min-h-[320px] font-mono text-sm leading-relaxed"
                  spellCheck={false}
                />
              </div>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  )
}

export const ToolsPage = PersonaPage
