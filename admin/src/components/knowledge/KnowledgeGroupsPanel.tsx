import { useEffect, useState } from "react"
import type { FormEvent, ReactNode } from "react"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"
import { FolderOpen, Pencil, Plus, Trash2 } from "lucide-react"
import {
  useCreateKnowledgeGroup,
  useDeleteKnowledgeGroup,
  useKnowledgeGroups,
  useUpdateKnowledgeGroup,
} from "@/hooks/useKnowledgeGroups"
import { useAgents } from "@/hooks/useAgents"
import { useFaqEntries } from "@/hooks/useFaq"
import { useDocuments } from "@/hooks/useKnowledge"
import type { KnowledgeDocument, KnowledgeGroup, FaqEntry, KnowledgeGroupPayload } from "@/types/api"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Textarea } from "@/components/ui/textarea"

interface GroupDraft {
  name: string
  description: string
  documentIds: string[]
  faqEntryIds: string[]
  agentIds: string[]
}

function initialDraft(group: KnowledgeGroup | null): GroupDraft {
  return group
    ? {
        name: group.name,
        description: group.description ?? "",
        documentIds: group.document_ids,
        faqEntryIds: group.faq_entry_ids,
        agentIds: group.agent_ids,
      }
    : { name: "", description: "", documentIds: [], faqEntryIds: [], agentIds: [] }
}

function toggleValue(values: string[], value: string) {
  return values.includes(value) ? values.filter((item) => item !== value) : [...values, value]
}

function ResourcePicker<T extends { id: string }>(props: {
  title: string
  empty: string
  items: T[]
  selected: string[]
  onToggle: (id: string) => void
  render: (item: T) => ReactNode
}) {
  const { title, empty, items, selected, onToggle, render } = props
  return (
    <fieldset className="space-y-2">
      <legend className="text-sm font-medium">{title}</legend>
      {!items.length ? (
        <p className="rounded-md border border-dashed border-border px-3 py-4 text-sm text-muted-foreground">
          {empty}
        </p>
      ) : (
        <div className="max-h-48 space-y-1 overflow-y-auto rounded-md border border-border p-2">
          {items.map((item) => (
            <label
              key={item.id}
              className="flex cursor-pointer items-start gap-2 rounded px-2 py-2 text-sm hover:bg-muted/50"
            >
              <input
                type="checkbox"
                checked={selected.includes(item.id)}
                onChange={() => onToggle(item.id)}
                className="mt-0.5 accent-primary"
              />
              <span className="min-w-0">{render(item)}</span>
            </label>
          ))}
        </div>
      )}
    </fieldset>
  )
}

function KnowledgeGroupDialog({
  open,
  onOpenChange,
  editing,
  documents,
  faqEntries,
  agents,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  editing: KnowledgeGroup | null
  documents: KnowledgeDocument[]
  faqEntries: FaqEntry[]
  agents: { id: string; name: string }[]
}) {
  const { t } = useTranslation()
  const createGroup = useCreateKnowledgeGroup()
  const updateGroup = useUpdateKnowledgeGroup()
  const [draft, setDraft] = useState<GroupDraft>(() => initialDraft(editing))
  const [dialogKey, setDialogKey] = useState<string | null>(null)
  const key = open ? editing?.id ?? "new" : null

  useEffect(() => {
    if (key !== dialogKey) {
      setDialogKey(key)
      if (key !== null) setDraft(initialDraft(editing))
    }
  }, [dialogKey, editing, key])

  const busy = createGroup.isPending || updateGroup.isPending
  const hasResources = draft.documentIds.length + draft.faqEntryIds.length > 0
  const save = async (event: FormEvent) => {
    event.preventDefault()
    const payload: KnowledgeGroupPayload = {
      name: draft.name.trim(),
      description: draft.description.trim() || null,
      document_ids: draft.documentIds,
      faq_entry_ids: draft.faqEntryIds,
      agent_ids: draft.agentIds,
    }
    try {
      if (editing) await updateGroup.mutateAsync({ id: editing.id, ...payload })
      else await createGroup.mutateAsync(payload)
      toast.success(t("knowledge.groups.saved"))
      onOpenChange(false)
    } catch {
      toast.error(t("knowledge.groups.saveError"))
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] max-w-2xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle>
            {editing ? t("knowledge.groups.edit") : t("knowledge.groups.createTitle")}
          </DialogTitle>
        </DialogHeader>
        <form onSubmit={save} className="space-y-5">
          <div className="space-y-2">
            <Label htmlFor="knowledge-group-name">{t("knowledge.groups.name")}</Label>
            <Input
              id="knowledge-group-name"
              value={draft.name}
              maxLength={120}
              onChange={(event) => setDraft({ ...draft, name: event.target.value })}
              autoFocus
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="knowledge-group-description">
              {t("knowledge.groups.description")}
            </Label>
            <Textarea
              id="knowledge-group-description"
              value={draft.description}
              onChange={(event) => setDraft({ ...draft, description: event.target.value })}
              className="min-h-20"
            />
          </div>

          <ResourcePicker
            title={t("knowledge.groups.documents")}
            empty={t("knowledge.groups.noDocuments")}
            items={documents}
            selected={draft.documentIds}
            onToggle={(id) => setDraft({ ...draft, documentIds: toggleValue(draft.documentIds, id) })}
            render={(document) => (
              <span className="block truncate" title={document.filename}>
                {document.filename}
                <span className="ms-2 text-xs text-muted-foreground">
                  {t(`knowledge.status.${document.status}`)}
                </span>
              </span>
            )}
          />

          <ResourcePicker
            title={t("knowledge.groups.faqEntries")}
            empty={t("knowledge.groups.noFaqEntries")}
            items={faqEntries}
            selected={draft.faqEntryIds}
            onToggle={(id) => setDraft({ ...draft, faqEntryIds: toggleValue(draft.faqEntryIds, id) })}
            render={(entry) => <span className="block line-clamp-2">{entry.question}</span>}
          />

          <fieldset className="space-y-2">
            <legend className="text-sm font-medium">{t("knowledge.groups.agents")}</legend>
            <p className="text-xs text-muted-foreground">{t("knowledge.groups.agentsHelp")}</p>
            {!agents.length ? (
              <p className="rounded-md border border-dashed border-border px-3 py-4 text-sm text-muted-foreground">
                {t("knowledge.groups.noAgents")}
              </p>
            ) : (
              <div className="grid gap-1 rounded-md border border-border p-2 sm:grid-cols-2">
                {agents.map((agent) => (
                  <label
                    key={agent.id}
                    className="flex cursor-pointer items-center gap-2 rounded px-2 py-2 text-sm hover:bg-muted/50"
                  >
                    <input
                      type="checkbox"
                      checked={draft.agentIds.includes(agent.id)}
                      onChange={() =>
                        setDraft({ ...draft, agentIds: toggleValue(draft.agentIds, agent.id) })
                      }
                      className="accent-primary"
                    />
                    <span>{agent.name}</span>
                  </label>
                ))}
              </div>
            )}
          </fieldset>

          {!hasResources && (
            <p className="text-xs text-destructive">{t("knowledge.groups.requireResource")}</p>
          )}
          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => onOpenChange(false)}
              disabled={busy}
            >
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={busy || !draft.name.trim() || !hasResources}>
              {busy ? t("common.saving") : t("common.save")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

export function KnowledgeGroupsPanel() {
  const { t } = useTranslation()
  const { data: groups, isLoading: groupsLoading } = useKnowledgeGroups()
  const { data: documents = [] } = useDocuments()
  const { data: faqEntries = [] } = useFaqEntries()
  const { data: agents = [] } = useAgents()
  const deleteGroup = useDeleteKnowledgeGroup()
  const [dialogOpen, setDialogOpen] = useState(false)
  const [editing, setEditing] = useState<KnowledgeGroup | null>(null)
  const agentNames = new Map(agents.map((agent) => [agent.id, agent.name]))

  const edit = (group: KnowledgeGroup) => {
    setEditing(group)
    setDialogOpen(true)
  }

  const create = () => {
    setEditing(null)
    setDialogOpen(true)
  }

  const remove = async (group: KnowledgeGroup) => {
    if (!window.confirm(t("knowledge.groups.deleteConfirm", { name: group.name }))) return
    try {
      await deleteGroup.mutateAsync(group.id)
      toast.success(t("knowledge.groups.deleted"))
    } catch {
      toast.error(t("knowledge.groups.deleteError"))
    }
  }

  return (
    <>
      <Card>
        <CardHeader className="flex flex-row items-start justify-between gap-4">
          <div>
            <CardTitle className="flex items-center gap-2 text-lg">
              <FolderOpen className="size-5 text-primary" />
              {t("knowledge.groups.title")}
            </CardTitle>
            <CardDescription>{t("knowledge.groups.subtitle")}</CardDescription>
          </div>
          <Button onClick={create} disabled={!documents.length && !faqEntries.length}>
            <Plus className="me-2 size-4" />{t("knowledge.groups.create")}
          </Button>
        </CardHeader>
        <CardContent className="space-y-3">
          {groupsLoading ? (
            <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
          ) : !groups?.length ? (
            <p className="rounded-md border border-dashed border-border px-4 py-6 text-center text-sm text-muted-foreground">
              {t("knowledge.groups.empty")}
            </p>
          ) : (
            groups.map((group) => {
              const assignedAgentNames = group.agent_ids
                .map((id) => agentNames.get(id))
                .filter((name): name is string => Boolean(name))
              return (
                <div
                  key={group.id}
                  className="flex flex-col gap-3 rounded-lg border border-border p-4 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="min-w-0 space-y-2">
                    <div>
                      <h3 className="truncate text-sm font-semibold">{group.name}</h3>
                      {group.description && (
                        <p className="mt-1 line-clamp-2 text-sm text-muted-foreground">
                          {group.description}
                        </p>
                      )}
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <Badge variant="secondary">
                        {t("knowledge.groups.documentCount", { count: group.document_ids.length })}
                      </Badge>
                      <Badge variant="secondary">
                        {t("knowledge.groups.faqCount", { count: group.faq_entry_ids.length })}
                      </Badge>
                      <Badge variant="outline">
                        {assignedAgentNames.length
                          ? assignedAgentNames.join(", ")
                          : t("knowledge.groups.noAgentsAssigned")}
                      </Badge>
                    </div>
                  </div>
                  <div className="flex shrink-0 items-center gap-1">
                    <Button variant="ghost" size="sm" onClick={() => edit(group)}>
                      <Pencil className="me-2 size-4" />{t("common.edit")}
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon"
                      className="text-destructive"
                      onClick={() => void remove(group)}
                      disabled={deleteGroup.isPending}
                      aria-label={t("common.delete")}
                    >
                      <Trash2 className="size-4" />
                    </Button>
                  </div>
                </div>
              )
            })
          )}
        </CardContent>
      </Card>

      <KnowledgeGroupDialog
        open={dialogOpen}
        onOpenChange={setDialogOpen}
        editing={editing}
        documents={documents}
        faqEntries={faqEntries}
        agents={agents}
      />
    </>
  )
}
