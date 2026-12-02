import { useEffect, useState } from "react"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"
import { useAgentKnowledgeGroups, useKnowledgeGroups, useSetAgentKnowledgeGroups } from "@/hooks/useKnowledgeGroups"
import type { Agent } from "@/types/api"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"

function sameIds(left: string[], right: string[]) {
  return left.length === right.length && left.every((id) => right.includes(id))
}

export function AgentKnowledgeGroupsCard({ agent }: { agent: Agent }) {
  const { t } = useTranslation()
  const { data: groups, isLoading: groupsLoading } = useKnowledgeGroups()
  const { data: assignedIds, isLoading: assignmentLoading } = useAgentKnowledgeGroups(agent.id)
  const saveGroups = useSetAgentKnowledgeGroups(agent.id)
  const [draftIds, setDraftIds] = useState<string[]>([])

  useEffect(() => {
    setDraftIds(assignedIds ?? [])
  }, [agent.id, assignedIds])

  const isDirty = assignedIds !== undefined && !sameIds(draftIds, assignedIds)
  const save = async () => {
    try {
      await saveGroups.mutateAsync(draftIds)
      toast.success(t("knowledge.groups.assignmentSaved"))
    } catch {
      toast.error(t("knowledge.groups.assignmentError"))
    }
  }

  return (
    <Card>
      <CardHeader className="flex flex-row items-start justify-between gap-4">
        <div>
          <CardTitle>{t("knowledge.groups.agentTitle")}</CardTitle>
          <CardDescription>{t("knowledge.groups.agentSubtitle")}</CardDescription>
        </div>
        <Button
          onClick={save}
          disabled={!isDirty || saveGroups.isPending || assignmentLoading}
        >
          {saveGroups.isPending ? t("common.saving") : t("common.save")}
        </Button>
      </CardHeader>
      <CardContent>
        {groupsLoading || assignmentLoading ? (
          <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
        ) : !groups?.length ? (
          <p className="rounded-md border border-dashed border-border px-4 py-6 text-center text-sm text-muted-foreground">
            {t("knowledge.groups.noGroupsForAgent")}
          </p>
        ) : (
          <ul className="divide-y divide-border">
            {groups.map((group) => {
              const count = group.document_ids.length + group.faq_entry_ids.length
              const checked = draftIds.includes(group.id)
              return (
                <li key={group.id}>
                  <label className="flex cursor-pointer items-start gap-3 py-3">
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() =>
                        setDraftIds((current) =>
                          current.includes(group.id)
                            ? current.filter((id) => id !== group.id)
                            : [...current, group.id]
                        )
                      }
                      className="mt-1 accent-primary"
                    />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-sm font-medium">{group.name}</span>
                      {group.description && (
                        <span className="mt-1 block text-xs text-muted-foreground">
                          {group.description}
                        </span>
                      )}
                      <span className="mt-1 block text-xs text-muted-foreground">
                        {t("knowledge.groups.resourceCount", { count })}
                      </span>
                    </span>
                  </label>
                </li>
              )
            })}
          </ul>
        )}
      </CardContent>
    </Card>
  )
}
