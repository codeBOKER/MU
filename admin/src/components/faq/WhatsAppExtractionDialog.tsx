import { useEffect, useMemo, useState } from "react"
import { Link } from "react-router-dom"
import { toast } from "sonner"
import { ArrowLeft, ArrowRight, LoaderCircle, Plus, Search, Sparkles } from "lucide-react"
import { useTranslation } from "react-i18next"
import type {
  FaqExtractionLanguage,
  FaqExtractionSuggestion,
} from "@/types/api"
import { useWahaChannels } from "@/hooks/useWaha"
import {
  useApproveFaqExtractionSuggestion,
  useDismissFaqExtractionSuggestion,
  useEditFaqExtractionSuggestion,
  useFaqExtractionConversations,
  useFaqExtractionJob,
  useFaqExtractionSuggestions,
  useRetryFaqExtraction,
  useStartFaqExtraction,
} from "@/hooks/useFaqExtraction"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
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

const MAX_SELECTION = 50
const PAGE_SIZE = 100

function accountLabel(channel: {
  display_name: string
  phone_number: string | null
  me: { pushName?: string } | null
}) {
  return [channel.me?.pushName || channel.display_name, channel.phone_number]
    .filter(Boolean)
    .join(" · ")
}

function SuggestionCard({
  suggestion,
  jobId,
}: {
  suggestion: FaqExtractionSuggestion
  jobId: string
}) {
  const { t } = useTranslation()
  const [question, setQuestion] = useState(
    suggestion.edited_question ?? suggestion.generated_question
  )
  const [answer, setAnswer] = useState(
    suggestion.edited_answer ?? suggestion.generated_answer
  )
  const editSuggestion = useEditFaqExtractionSuggestion(jobId)
  const approveSuggestion = useApproveFaqExtractionSuggestion(jobId)
  const dismissSuggestion = useDismissFaqExtractionSuggestion(jobId)
  const pending =
    editSuggestion.isPending || approveSuggestion.isPending || dismissSuggestion.isPending
  const isPending = suggestion.status === "pending"

  const saveEdit = async () => {
    try {
      await editSuggestion.mutateAsync({ id: suggestion.id, question, answer })
      toast.success(t("faq.extraction.saved"))
    } catch {
      toast.error(t("faq.extraction.actionError"))
    }
  }

  const accept = async () => {
    try {
      await approveSuggestion.mutateAsync({ id: suggestion.id, question, answer })
      toast.success(t("faq.extraction.accepted"))
    } catch {
      toast.error(t("faq.extraction.actionError"))
    }
  }

  const dismiss = async () => {
    try {
      await dismissSuggestion.mutateAsync(suggestion.id)
      toast.success(t("faq.extraction.dismissed"))
    } catch {
      toast.error(t("faq.extraction.actionError"))
    }
  }

  const statusKey = suggestion.status === "approved" ? "accepted" : suggestion.status

  return (
    <Card>
      <CardHeader className="space-y-2 pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Badge variant="secondary">{t("faq.extraction.category", { category: suggestion.category })}</Badge>
          <Badge variant={suggestion.status === "pending" ? "outline" : "secondary"}>
            {suggestion.status === "pending"
              ? t("faq.extraction.status.review")
              : t(`faq.extraction.${statusKey}`)}
          </Badge>
        </div>
        <p className="text-xs text-muted-foreground">
          {t("faq.extraction.sourceDetails", {
            id: suggestion.conversation_id,
            count: suggestion.source_message_ids.length,
          })}
        </p>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="space-y-2">
          <Label htmlFor={`faq-extract-question-${suggestion.id}`}>{t("faq.question")}</Label>
          {isPending ? (
            <Input
              id={`faq-extract-question-${suggestion.id}`}
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              maxLength={1000}
            />
          ) : (
            <p className="text-sm font-medium">{suggestion.edited_question ?? suggestion.generated_question}</p>
          )}
        </div>
        <div className="space-y-2">
          <Label htmlFor={`faq-extract-answer-${suggestion.id}`}>{t("faq.answer")}</Label>
          {isPending ? (
            <Textarea
              id={`faq-extract-answer-${suggestion.id}`}
              value={answer}
              onChange={(event) => setAnswer(event.target.value)}
              className="min-h-24"
              maxLength={12000}
            />
          ) : (
            <p className="whitespace-pre-wrap text-sm text-muted-foreground">
              {suggestion.edited_answer ?? suggestion.generated_answer}
            </p>
          )}
        </div>
        <details className="rounded-md border border-border px-3 py-2">
          <summary className="cursor-pointer text-sm font-medium">
            {t("faq.extraction.sourceMessages")}
          </summary>
          <ul className="mt-2 space-y-1">
            {suggestion.source_messages.length > 0
              ? suggestion.source_messages.map((message) => (
                  <li key={message.message_id} className="rounded-md bg-muted/50 p-2">
                    <p className="text-xs font-medium">
                      {message.direction === "out"
                        ? t("faq.extraction.companySpeaker")
                        : t("faq.extraction.customerSpeaker")}
                    </p>
                    <p className="my-1 whitespace-pre-wrap text-sm">{message.text}</p>
                    <code className="break-all text-xs text-muted-foreground">{message.message_id}</code>
                  </li>
                ))
              : suggestion.source_message_ids.map((messageId) => (
                  <li key={messageId}>
                    <code className="break-all text-xs text-muted-foreground">{messageId}</code>
                  </li>
                ))}
          </ul>
        </details>
        {isPending && (
          <div className="flex flex-wrap justify-end gap-2">
            <Button variant="outline" onClick={saveEdit} disabled={pending || !question.trim() || !answer.trim()}>
              {editSuggestion.isPending ? t("faq.extraction.saving") : t("faq.extraction.saveEdit")}
            </Button>
            <Button variant="ghost" onClick={dismiss} disabled={pending}>
              {dismissSuggestion.isPending ? t("faq.extraction.dismissing") : t("faq.extraction.dismiss")}
            </Button>
            <Button onClick={accept} disabled={pending || !question.trim() || !answer.trim()}>
              {approveSuggestion.isPending ? t("faq.extraction.accepting") : t("faq.extraction.accept")}
            </Button>
          </div>
        )}
      </CardContent>
    </Card>
  )
}

export function WhatsAppExtractionDialog({
  open,
  onOpenChange,
  initialJobId,
  onJobStarted,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  initialJobId: string | null
  onJobStarted: (jobId: string) => void
}) {
  const { t, i18n } = useTranslation()
  const { data: channels = [], isLoading: accountsLoading } = useWahaChannels()
  const [selectedAccountId, setSelectedAccountId] = useState("")
  const [selectedConversationIds, setSelectedConversationIds] = useState<Set<string>>(new Set())
  const [language, setLanguage] = useState<FaqExtractionLanguage>("source")
  const [search, setSearch] = useState("")
  const [offset, setOffset] = useState(0)
  const [touched, setTouched] = useState(false)
  const [jobId, setJobId] = useState<string | null>(initialJobId)
  const startExtraction = useStartFaqExtraction()

  useEffect(() => {
    if (!open) return
    setJobId(initialJobId)
    setSelectedConversationIds(new Set())
    setLanguage("source")
    setSearch("")
    setOffset(0)
    setTouched(false)
    if (!initialJobId) setSelectedAccountId("")
  }, [open, initialJobId])

  const effectiveAccountId = channels.some((channel) => channel.id === selectedAccountId)
    ? selectedAccountId
    : channels[0]?.id ?? ""
  const { data: conversationPage, isLoading: conversationsLoading } =
    useFaqExtractionConversations(effectiveAccountId || null, search, offset)
  const { data: job, isLoading: jobLoading } = useFaqExtractionJob(jobId)
  const retryExtraction = useRetryFaqExtraction()
  const isFinished = job?.status === "completed" || job?.status === "failed"
  const { data: suggestions = [], isLoading: suggestionsLoading } =
    useFaqExtractionSuggestions(jobId, Boolean(isFinished))

  const pageCount = conversationPage ? Math.max(1, Math.ceil(conversationPage.total / PAGE_SIZE)) : 1
  const pageNumber = Math.floor(offset / PAGE_SIZE) + 1
  const allVisibleSelected = Boolean(
    conversationPage?.items.length &&
      conversationPage.items.every((conversation) => selectedConversationIds.has(conversation.id))
  )

  const accountSelectOptions = useMemo(
    () => channels.map((channel) => ({ id: channel.id, label: accountLabel(channel) })),
    [channels]
  )
  const jobAccountLabel = job
    ? accountSelectOptions.find((account) => account.id === job.channel_instance_id)?.label ??
      job.channel_instance_id
    : ""
  const jobLanguageKey =
    job?.target_language === "en"
      ? "faq.extraction.languageEnglish"
      : job?.target_language === "es"
        ? "faq.extraction.languageSpanish"
        : job?.target_language === "ar"
          ? "faq.extraction.languageArabic"
          : "faq.extraction.languageSource"

  const toggleConversation = (conversationId: string, checked: boolean) => {
    setSelectedConversationIds((current) => {
      const next = new Set(current)
      if (checked && next.size < MAX_SELECTION) next.add(conversationId)
      else if (!checked) next.delete(conversationId)
      return next
    })
  }

  const toggleVisible = () => {
    if (!conversationPage) return
    setSelectedConversationIds((current) => {
      const next = new Set(current)
      if (allVisibleSelected) {
        conversationPage.items.forEach((conversation) => next.delete(conversation.id))
      } else {
        for (const conversation of conversationPage.items) {
          if (next.size >= MAX_SELECTION) break
          next.add(conversation.id)
        }
      }
      return next
    })
  }

  const start = async () => {
    setTouched(true)
    if (!effectiveAccountId || selectedConversationIds.size === 0) return
    try {
      const created = await startExtraction.mutateAsync({
        channel_instance_id: effectiveAccountId,
        conversation_ids: [...selectedConversationIds],
        target_language: language,
      })
      setJobId(created.id)
      onJobStarted(created.id)
    } catch {
      toast.error(t("faq.extraction.startError"))
    }
  }

  const statusLabel = (value: string) =>
    t(`faq.extraction.status.${value}`, { defaultValue: value })
  const showSetup = !jobId

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] max-w-4xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Sparkles className="h-5 w-5" />
            {showSetup ? t("faq.extraction.title") : t("faq.extraction.reviewTitle")}
          </DialogTitle>
          {showSetup && <CardDescription>{t("faq.extraction.description")}</CardDescription>}
        </DialogHeader>

        {showSetup ? (
          <div className="space-y-5">
            {accountsLoading ? (
              <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
            ) : channels.length === 0 ? (
              <Card>
                <CardContent className="flex flex-col items-start gap-4 pt-6">
                  <p className="text-sm text-muted-foreground">{t("faq.extraction.noAccounts")}</p>
                  <Button asChild>
                    <Link to="/channels">
                      <Plus className="me-2 h-4 w-4" />
                      {t("faq.extraction.addAccount")}
                    </Link>
                  </Button>
                </CardContent>
              </Card>
            ) : (
              <>
                <div className="grid gap-2 sm:max-w-xl">
                  <Label htmlFor="faq-extraction-account">{t("faq.extraction.account")}</Label>
                  <select
                    id="faq-extraction-account"
                    className="h-10 rounded-md border border-input bg-background px-3 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                    value={effectiveAccountId}
                    onChange={(event) => {
                      setSelectedAccountId(event.target.value)
                      setSelectedConversationIds(new Set())
                      setOffset(0)
                    }}
                  >
                    <option value="" disabled>{t("faq.extraction.accountPlaceholder")}</option>
                    {accountSelectOptions.map((account) => (
                      <option key={account.id} value={account.id}>{account.label}</option>
                    ))}
                  </select>
                  <Button asChild variant="link" className="w-fit px-0">
                    <Link to="/channels">{t("faq.extraction.addAccount")}</Link>
                  </Button>
                </div>

                <section className="space-y-3">
                  <div className="flex flex-wrap items-end justify-between gap-3">
                    <div>
                      <h3 className="text-sm font-medium">{t("faq.extraction.selectConversations")}</h3>
                      <p className="text-xs text-muted-foreground">
                        {t("faq.extraction.selectedCount", {
                          count: selectedConversationIds.size,
                          max: MAX_SELECTION,
                        })}
                      </p>
                    </div>
                    <div className="flex gap-2">
                      <Button type="button" variant="outline" size="sm" onClick={toggleVisible} disabled={!conversationPage?.items.length}>
                        {allVisibleSelected ? t("faq.extraction.clearSelection") : t("faq.extraction.selectAll")}
                      </Button>
                      <div className="relative w-56">
                        <Search className="pointer-events-none absolute start-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
                        <Input
                          value={search}
                          onChange={(event) => {
                            setSearch(event.target.value)
                            setOffset(0)
                          }}
                          placeholder={t("faq.extraction.search")}
                          className="ps-9"
                        />
                      </div>
                    </div>
                  </div>

                  <div className="max-h-80 overflow-y-auto rounded-lg border border-border">
                    {conversationsLoading ? (
                      <p className="p-5 text-sm text-muted-foreground">{t("common.loading")}</p>
                    ) : !conversationPage?.items.length ? (
                      <p className="p-5 text-sm text-muted-foreground">
                        {conversationPage?.total ? t("faq.extraction.noSearchResults") : t("faq.extraction.noConversations")}
                      </p>
                    ) : (
                      <ul className="divide-y divide-border">
                        {conversationPage.items.map((conversation) => {
                          const checked = selectedConversationIds.has(conversation.id)
                          const disabled = !checked && selectedConversationIds.size >= MAX_SELECTION
                          const name = conversation.display_name || conversation.wa_id || conversation.id
                          return (
                            <li key={conversation.id}>
                              <label className="flex cursor-pointer items-start gap-3 p-3 hover:bg-muted/50">
                                <input
                                  type="checkbox"
                                  className="mt-1 h-4 w-4 accent-brand"
                                  checked={checked}
                                  disabled={disabled}
                                  onChange={(event) => toggleConversation(conversation.id, event.target.checked)}
                                />
                                <span className="min-w-0 flex-1">
                                  <span className="block truncate text-sm font-medium">{name}</span>
                                  <span className="mt-1 block text-xs text-muted-foreground">
                                    {t("faq.extraction.conversationCount", {
                                      count: conversation.message_count,
                                      date: new Date(`${conversation.last_message_at}Z`).toLocaleDateString(i18n.language),
                                    })}
                                  </span>
                                </span>
                              </label>
                            </li>
                          )
                        })}
                      </ul>
                    )}
                  </div>
                  {conversationPage && conversationPage.total > PAGE_SIZE && (
                    <div className="flex items-center justify-end gap-2">
                      <span className="text-xs text-muted-foreground">{pageNumber} / {pageCount}</span>
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
                        disabled={offset === 0}
                      >
                        <ArrowLeft className="me-1 h-4 w-4 rtl:rotate-180" />{t("faq.extraction.previous")}
                      </Button>
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={() => setOffset(offset + PAGE_SIZE)}
                        disabled={offset + PAGE_SIZE >= conversationPage.total}
                      >
                        {t("faq.extraction.next")}<ArrowRight className="ms-1 h-4 w-4 rtl:rotate-180" />
                      </Button>
                    </div>
                  )}
                  {touched && selectedConversationIds.size === 0 && (
                    <p className="text-xs text-destructive">{t("faq.extraction.selectionRequired")}</p>
                  )}
                </section>

                <div className="grid gap-2 sm:max-w-xl">
                  <Label htmlFor="faq-extraction-language">{t("faq.extraction.language")}</Label>
                  <select
                    id="faq-extraction-language"
                    className="h-10 rounded-md border border-input bg-background px-3 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                    value={language}
                    onChange={(event) => setLanguage(event.target.value as FaqExtractionLanguage)}
                  >
                    <option value="source">{t("faq.extraction.languageSource")}</option>
                    <option value="en">{t("faq.extraction.languageEnglish")}</option>
                    <option value="es">{t("faq.extraction.languageSpanish")}</option>
                    <option value="ar">{t("faq.extraction.languageArabic")}</option>
                  </select>
                </div>
                <DialogFooter>
                  <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
                    {t("common.cancel")}
                  </Button>
                  <Button
                    type="button"
                    onClick={start}
                    disabled={startExtraction.isPending || !effectiveAccountId}
                  >
                    {startExtraction.isPending ? (
                      <LoaderCircle className="me-2 h-4 w-4 animate-spin" />
                    ) : (
                      <Sparkles className="me-2 h-4 w-4" />
                    )}
                    {startExtraction.isPending ? t("faq.extraction.starting") : t("faq.extraction.start")}
                  </Button>
                </DialogFooter>
              </>
            )}
          </div>
        ) : jobLoading || !job ? (
          <div className="flex items-center gap-2 py-8 text-sm text-muted-foreground">
            <LoaderCircle className="h-4 w-4 animate-spin" />{t("common.loading")}
          </div>
        ) : (
          <div className="space-y-5">
            <Card>
              <CardHeader className="pb-3">
                <div className="flex items-center justify-between gap-3">
                  <CardTitle className="text-base">{statusLabel(job.status)}</CardTitle>
                  <Badge variant={job.status === "failed" ? "destructive" : "secondary"}>
                    {statusLabel(job.status)}
                  </Badge>
                </div>
                <CardDescription>
                  {job.status === "failed"
                    ? t("faq.extraction.jobFailed")
                    : t("faq.extraction.jobProgress", {
                        processed: job.processed_conversations,
                        total: job.total_conversations,
                        messages: job.processed_messages,
                        totalMessages: job.total_messages,
                      })}
                </CardDescription>
                <p className="text-xs text-muted-foreground">
                  {t("faq.extraction.jobAccountLanguage", {
                    account: jobAccountLabel,
                    language: t(jobLanguageKey),
                  })}
                </p>
              </CardHeader>
              {job.status === "failed" && (
                <CardContent className="pt-0">
                  <Button
                    variant="outline"
                    onClick={async () => {
                      try {
                        await retryExtraction.mutateAsync(job.id)
                        toast.success(t("faq.extraction.retried"))
                      } catch {
                        toast.error(t("faq.extraction.startError"))
                      }
                    }}
                    disabled={retryExtraction.isPending}
                  >
                    {retryExtraction.isPending ? t("faq.extraction.retrying") : t("faq.extraction.retry")}
                  </Button>
                </CardContent>
              )}
              {job.status === "processing" && (
                <CardContent className="pt-0">
                  <div className="h-2 overflow-hidden rounded-full bg-muted">
                    <div
                      className="h-full bg-brand transition-all"
                      style={{ width: `${Math.min(100, (job.processed_conversations / Math.max(1, job.total_conversations)) * 100)}%` }}
                    />
                  </div>
                </CardContent>
              )}
            </Card>

            {(job.status === "completed" || job.status === "failed") && (
              <div className="space-y-3">
                <div className="flex items-center justify-between gap-3">
                  <h3 className="text-sm font-medium">{t("faq.extraction.reviewTitle")}</h3>
                  <Badge variant="outline">{t("faq.extraction.suggestionCount", { count: suggestions.length })}</Badge>
                </div>
                {suggestionsLoading ? (
                  <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
                ) : suggestions.length === 0 ? (
                  <p className="rounded-lg border border-border p-5 text-center text-sm text-muted-foreground">
                    {t("faq.extraction.noSuggestions")}
                  </p>
                ) : (
                  <div className="space-y-3">
                    {suggestions.map((suggestion) => (
                      <SuggestionCard key={suggestion.id} suggestion={suggestion} jobId={job.id} />
                    ))}
                  </div>
                )}
              </div>
            )}
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
                {t("common.cancel")}
              </Button>
            </DialogFooter>
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}
