import { useEffect, useState } from "react"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"
import { Plus, Trash2 } from "lucide-react"
import { useAgents, useCreateAgent, useDeleteAgent, useUpdateAgent } from "@/hooks/useAgents"
import { useToolRegistry } from "@/hooks/useAgentConfig"
import type { Agent, ModuleInfo } from "@/types/api"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { Switch } from "@/components/ui/switch"
import { SchemaForm, type ConfigValues } from "@/components/tools/SchemaForm"
import { AgentKnowledgeGroupsCard } from "@/components/knowledge/AgentKnowledgeGroupsCard"
import { LogoLoader } from "@/components/shared/LogoLoader"

function AgentToolsCard({ agent, module }: { agent: Agent; module: ModuleInfo }) {
  const { t } = useTranslation()
  const updateAgent = useUpdateAgent(agent.id)
  const [configDraft, setConfigDraft] = useState<ConfigValues | null>(null)

  const writeEnabled = async (changes: Record<string, boolean>) => {
    try {
      await updateAgent.mutateAsync({
        enabled_tools: { ...agent.enabled_tools, ...changes },
      })
      toast.success(t("agents.saved"))
    } catch {
      toast.error(t("agents.saveError"))
    }
  }

  const allEnabled = module.tools.every((tool) => tool.enabled)
  const currentConfig = agent.tool_config[module.config_key] ?? module.config ?? {}

  const saveConfig = async () => {
    if (configDraft === null) return
    try {
      await updateAgent.mutateAsync({
        tool_config: { ...agent.tool_config, [module.config_key]: configDraft },
      })
      setConfigDraft(null)
      toast.success(t("agents.saved"))
    } catch {
      toast.error(t("agents.saveError"))
    }
  }

  return (
    <Card>
      <CardHeader className="flex flex-row items-start justify-between gap-4">
        <div>
          <CardTitle className="font-mono text-lg">{module.name}</CardTitle>
          <CardDescription>
            {t("agents.toolsCount", { count: module.tools.length })}
          </CardDescription>
        </div>
        {module.tools.length > 0 && (
          <label className="flex items-center gap-2 text-xs text-muted-foreground">
            <span>{t("tools.wholeModule")}</span>
            <Switch
              checked={allEnabled}
              onCheckedChange={(enabled) =>
                writeEnabled(Object.fromEntries(module.tools.map((tool) => [tool.name, enabled])))
              }
              disabled={updateAgent.isPending}
              aria-label={`${module.name} — ${t("tools.wholeModule")}`}
            />
          </label>
        )}
      </CardHeader>
      <CardContent className="space-y-5">
        <ul className="space-y-3">
          {module.tools.map((tool) => (
            <li key={tool.name} className="flex items-start justify-between gap-4">
              <div className="min-w-0">
                <code className="text-sm font-medium">{tool.name}</code>
                <p className="mt-1 line-clamp-2 text-xs text-muted-foreground">
                  {tool.description.split("\n")[0]}
                </p>
              </div>
              <Switch
                checked={tool.enabled}
                onCheckedChange={(enabled) => writeEnabled({ [tool.name]: enabled })}
                disabled={updateAgent.isPending}
                aria-label={tool.name}
              />
            </li>
          ))}
        </ul>
        {module.config_schema && (
          <div className="space-y-3 border-t border-border pt-4">
            <h3 className="text-sm font-semibold">{t("tools.settings")}</h3>
            <SchemaForm
              schema={module.config_schema}
              values={configDraft ?? currentConfig}
              onChange={setConfigDraft}
              idPrefix={`${agent.id}-${module.name}`}
            />
            <Button
              size="sm"
              onClick={saveConfig}
              disabled={configDraft === null || updateAgent.isPending}
            >
              {updateAgent.isPending ? t("common.saving") : t("common.save")}
            </Button>
          </div>
        )}
      </CardContent>
    </Card>
  )
}

export function AgentPage() {
  const { t } = useTranslation()
  const { data: agents, isLoading, isError, refetch } = useAgents()
  const createAgent = useCreateAgent()
  const deleteAgent = useDeleteAgent()
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [draft, setDraft] = useState<{ name: string; instructions: string } | null>(null)
  const selected = agents?.find((agent) => agent.id === selectedId) ?? agents?.[0]
  const updateAgent = useUpdateAgent(selected?.id ?? "")
  const { data: tools } = useToolRegistry(selected?.id)

  useEffect(() => {
    if (!selectedId && agents?.length) setSelectedId(agents[0].id)
    if (selectedId && agents?.length && !agents.some((agent) => agent.id === selectedId)) {
      setSelectedId(agents[0].id)
    }
  }, [agents, selectedId])

  useEffect(() => setDraft(null), [selected?.id])

  const values = draft ?? (selected ? { name: selected.name, instructions: selected.instructions } : null)
  const isDirty = Boolean(
    selected && values &&
    (values.name !== selected.name || values.instructions !== selected.instructions)
  )

  const save = async () => {
    if (!selected || !values) return
    try {
      await updateAgent.mutateAsync(values)
      setDraft(null)
      toast.success(t("agents.saved"))
    } catch {
      toast.error(t("agents.saveError"))
    }
  }

  const add = async () => {
    try {
      const created = await createAgent.mutateAsync({ name: t("agents.newName"), instructions: "" })
      setSelectedId(created.id)
      toast.success(t("agents.created"))
    } catch {
      toast.error(t("agents.createError"))
    }
  }

  const remove = async () => {
    if (!selected || !agents || agents.length <= 1) return
    if (!window.confirm(t("agents.deleteConfirm", { name: selected.name }))) return
    try {
      await deleteAgent.mutateAsync(selected.id)
      setSelectedId(null)
      toast.success(t("agents.deleted"))
    } catch {
      toast.error(t("agents.deleteError"))
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold">{t("agents.title")}</h1>
          <p className="text-muted-foreground">{t("agents.subtitle")}</p>
        </div>
        <Button onClick={add} disabled={createAgent.isPending}>
          <Plus className="me-2 size-4" />{t("agents.create")}
        </Button>
      </div>

      {isLoading && !agents ? (
        <LogoLoader label={t("common.loading")} />
      ) : isError && !agents ? (
        <Card>
          <CardContent className="flex flex-wrap items-center justify-between gap-4 pt-6">
            <p className="text-sm text-muted-foreground">{t("agents.loadError")}</p>
            <Button variant="outline" onClick={() => void refetch()}>
              {t("common.retry")}
            </Button>
          </CardContent>
        </Card>
      ) : !selected || !values ? (
        <Card>
          <CardContent className="flex flex-wrap items-center justify-between gap-4 pt-6">
            <p className="text-sm text-muted-foreground">{t("agents.empty")}</p>
            <Button onClick={add} disabled={createAgent.isPending}>
              <Plus className="me-2 size-4" />{t("agents.create")}
            </Button>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-4">
          <nav aria-label={t("agents.title")} className="flex gap-2 overflow-x-auto pb-1">
            {agents?.map((agent) => (
              <button
                key={agent.id}
                type="button"
                onClick={() => setSelectedId(agent.id)}
                className={`min-w-48 rounded-lg border p-3 text-start text-sm transition-colors ${
                  agent.id === selected.id
                    ? "border-primary/50 bg-primary/10 text-foreground"
                    : "border-border bg-card text-muted-foreground hover:bg-muted/50"
                }`}
              >
                <span className="block truncate font-medium">{agent.name}</span>
                {agent.is_default && (
                  <span className="mt-1 block text-xs text-muted-foreground">{t("agents.default")}</span>
                )}
              </button>
            ))}
          </nav>

          <div className="space-y-6">
            <Card>
              <CardHeader className="flex flex-row items-start justify-between gap-4">
                <div>
                  <CardTitle>{t("agents.policyTitle")}</CardTitle>
                  <CardDescription>{t("agents.policyDescription")}</CardDescription>
                </div>
                <div className="flex items-center gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={remove}
                    disabled={deleteAgent.isPending || (agents?.length ?? 0) <= 1}
                    title={(agents?.length ?? 0) <= 1 ? t("agents.deleteLastHelp") : undefined}
                  >
                    <Trash2 className="me-2 size-4" />{t("common.delete")}
                  </Button>
                  <Button onClick={save} disabled={!isDirty || updateAgent.isPending}>
                    {updateAgent.isPending ? t("common.saving") : t("common.save")}
                  </Button>
                </div>
              </CardHeader>
              <CardContent className="space-y-4">
                {(agents?.length ?? 0) <= 1 && (
                  <p className="text-xs text-muted-foreground">{t("agents.deleteLastHelp")}</p>
                )}
                <div className="space-y-2">
                  <label htmlFor="agent-name" className="text-sm font-medium">{t("agents.name")}</label>
                  <Input
                    id="agent-name"
                    value={values.name}
                    onChange={(event) => setDraft({ ...values, name: event.target.value })}
                  />
                </div>
                <div className="space-y-2">
                  <label htmlFor="agent-instructions" className="text-sm font-medium">{t("agents.instructions")}</label>
                  <Textarea
                    id="agent-instructions"
                    value={values.instructions}
                    onChange={(event) => setDraft({ ...values, instructions: event.target.value })}
                    className="min-h-[240px] font-mono text-sm leading-relaxed"
                    spellCheck={false}
                  />
                </div>
              </CardContent>
            </Card>

            <AgentKnowledgeGroupsCard agent={selected} />

            <section className="space-y-3">
              <div>
                <h2 className="text-lg font-semibold">{t("agents.availableTools")}</h2>
                <p className="text-sm text-muted-foreground">{t("agents.toolsDescription")}</p>
              </div>
              <div className="grid gap-4 lg:grid-cols-2">
                {tools?.modules.map((module) => (
                  <AgentToolsCard key={`${selected.id}-${module.name}`} agent={selected} module={module} />
                ))}
              </div>
            </section>
          </div>
        </div>
      )}
    </div>
  )
}

export const PromptPage = AgentPage
