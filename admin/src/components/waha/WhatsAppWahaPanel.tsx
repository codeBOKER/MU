import { useEffect, useRef, useState } from "react"
import {
  CheckCircle2,
  Loader2,
  LogOut,
  Plus,
  QrCode,
  RefreshCw,
  RotateCw,
  MessageSquare,
  Smartphone,
  Trash2,
  WifiOff,
} from "lucide-react"
import { useTranslation } from "react-i18next"
import { Link } from "react-router-dom"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { ConfirmDialog } from "@/components/shared/ConfirmDialog"
import {
  useCreateWahaChannel,
  useDeleteWahaChannel,
  useWahaChannelAction,
  useWahaChannelQr,
  useWahaChannelSyncChats,
  useWahaChannels,
} from "@/hooks/useWaha"
import { cn } from "@/lib/utils"
import type { WahaChannel } from "@/types/api"

function statusBadge(status: string) {
  if (status === "WORKING") return "border-success/40 bg-success/15 text-foreground"
  if (status === "SCAN_QR_CODE") return "border-brand/50 bg-brand/15 text-foreground"
  if (status === "STARTING") return "border-warning/40 bg-warning/15 text-foreground"
  if (status === "FAILED") return "border-destructive/40 bg-destructive/15 text-destructive"
  return "border-border bg-muted text-muted-foreground"
}

function accountLabel(channel: WahaChannel) {
  return channel.me?.pushName || channel.display_name
}

function apiErrorMessage(error: unknown, fallback: string) {
  const detail = (
    error as {
      response?: {
        data?: { detail?: string | { message?: string } }
      }
    }
  )?.response?.data?.detail
  if (typeof detail === "string") return detail
  if (detail && typeof detail.message === "string") return detail.message
  return fallback
}

export function WhatsAppWahaPanel() {
  const { t } = useTranslation()
  const { data: channels = [], isLoading, isError, refetch } = useWahaChannels()
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const selected = channels.find((channel) => channel.id === selectedId) ?? channels[0] ?? null
  const activeId = selected?.id ?? null
  const createMutation = useCreateWahaChannel()
  const actionMutation = useWahaChannelAction()
  const deleteMutation = useDeleteWahaChannel()
  const syncMutation = useWahaChannelSyncChats(activeId)
  const { mutate: syncChats } = syncMutation
  const [displayName, setDisplayName] = useState("")
  const [confirmDelete, setConfirmDelete] = useState(false)
  const requestId = useRef<string | null>(null)
  const syncedAccount = useRef<string | null>(null)

  const needsQr = selected?.status === "SCAN_QR_CODE"
  const {
    data: qr,
    isLoading: qrLoading,
    isFetching: qrFetching,
    isError: qrError,
    refetch: refetchQr,
  } = useWahaChannelQr(activeId, needsQr)

  useEffect(() => {
    if (!selected || selected.status !== "WORKING") {
      if (selected?.id === syncedAccount.current) syncedAccount.current = null
      return
    }
    if (syncedAccount.current !== selected.id) {
      syncedAccount.current = selected.id
      syncChats(20)
    }
  }, [selected, syncChats])

  const addAccount = () => {
    if (!requestId.current) requestId.current = crypto.randomUUID()
    createMutation.mutate(
      {
        display_name:
          displayName.trim() ||
          t("whatsapp.defaultAccountName", { number: channels.length + 1 }),
        request_id: requestId.current,
      },
      {
        onSuccess: (channel) => {
          setSelectedId(channel.id)
          setDisplayName("")
          requestId.current = null
        },
      }
    )
  }

  const runAction = (action: "restart" | "disconnect") => {
    if (selected) actionMutation.mutate({ channelId: selected.id, action })
  }

  const deleteSelected = () => {
    if (!selected) return
    deleteMutation.mutate(selected.id, {
      onSuccess: () => {
        setConfirmDelete(false)
        setSelectedId(null)
      },
    })
  }

  const statusKey: Record<string, string> = {
    WORKING: "working",
    SCAN_QR_CODE: "scanQr",
    STARTING: "starting",
    STOPPED: "stopped",
    FAILED: "failed",
    UNREACHABLE: "unreachable",
  }
  const statusText = (status: string) =>
    t(`whatsapp.status.${statusKey[status] ?? "unknown"}`, {
      defaultValue: status.replaceAll("_", " "),
    })

  return (
    <div className="space-y-5">
      <Card>
        <CardHeader className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div className="space-y-1">
            <CardTitle className="text-base">{t("whatsapp.accountsTitle")}</CardTitle>
            <CardDescription>{t("whatsapp.accountsDescription")}</CardDescription>
          </div>
          <Button type="button" onClick={addAccount} disabled={createMutation.isPending}>
            {createMutation.isPending ? (
              <Loader2 className="animate-spin" aria-hidden="true" />
            ) : (
              <Plus aria-hidden="true" />
            )}
            {t("whatsapp.actions.addAccount")}
          </Button>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-2 sm:max-w-md">
            <Label htmlFor="waha-account-name">{t("whatsapp.accountName")}</Label>
            <Input
              id="waha-account-name"
              value={displayName}
              onChange={(event) => setDisplayName(event.target.value)}
              placeholder={t("whatsapp.accountNamePlaceholder")}
              maxLength={255}
            />
          </div>

          {createMutation.isError && (
            <div role="alert" className="rounded-lg border border-destructive/30 bg-destructive/10 p-3 text-sm text-destructive">
              {apiErrorMessage(createMutation.error, t("whatsapp.actionError"))}
            </div>
          )}

          {isLoading ? (
            <div className="flex items-center gap-2 py-4 text-sm text-muted-foreground">
              <Loader2 className="size-4 animate-spin" aria-hidden="true" />
              {t("common.loading")}
            </div>
          ) : isError ? (
            <div role="alert" className="flex items-start gap-3 rounded-lg border border-destructive/30 bg-destructive/10 p-4 text-sm">
              <WifiOff className="mt-0.5 size-4 shrink-0 text-destructive" aria-hidden="true" />
              <div className="flex-1 space-y-1">
                <p className="font-medium text-destructive">{t("whatsapp.unreachableTitle")}</p>
                <p className="text-muted-foreground">{t("whatsapp.unreachableDescription")}</p>
              </div>
              <Button type="button" variant="outline" size="sm" onClick={() => refetch()}>
                <RefreshCw aria-hidden="true" />
                {t("whatsapp.actions.refresh")}
              </Button>
            </div>
          ) : channels.length === 0 ? (
            <p className="rounded-lg border border-dashed border-border p-5 text-sm text-muted-foreground">
              {t("whatsapp.emptyAccounts")}
            </p>
          ) : (
            <div className="grid gap-3 md:grid-cols-2">
              {channels.map((channel) => (
                <button
                  key={channel.id}
                  type="button"
                  aria-pressed={channel.id === activeId}
                  onClick={() => setSelectedId(channel.id)}
                  className="rounded-lg text-start focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
                >
                  <Card className={cn("h-full transition-colors hover:border-foreground/30", channel.id === activeId && "border-brand ring-2 ring-brand/30")}>
                    <CardContent className="flex items-start justify-between gap-3 p-4">
                      <div className="min-w-0 space-y-1">
                        <p className="truncate text-sm font-medium">{accountLabel(channel)}</p>
                        <p className="truncate text-xs text-muted-foreground">
                          {channel.phone_number ? `+${channel.phone_number}` : channel.display_name}
                        </p>
                      </div>
                      <Badge variant="outline" className={cn("shrink-0 font-medium", statusBadge(channel.status))}>
                        {statusText(channel.status)}
                      </Badge>
                    </CardContent>
                  </Card>
                </button>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {selected && (
        <Card>
          <CardHeader className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
            <div className="flex min-w-0 items-start gap-3">
              <span className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-brand/15 text-foreground">
                <QrCode className="size-5" aria-hidden="true" />
              </span>
              <div className="min-w-0 space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <CardTitle className="text-base">{accountLabel(selected)}</CardTitle>
                  <Badge variant="outline" className={cn("font-medium", statusBadge(selected.status))}>
                    {statusText(selected.status)}
                  </Badge>
                </div>
                <CardDescription>
                  {selected.phone_number ? `+${selected.phone_number}` : t("whatsapp.sessionDescription")}
                  {selected.last_connected_at && ` · ${t("whatsapp.lastConnected", { date: new Date(selected.last_connected_at).toLocaleString() })}`}
                </CardDescription>
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={actionMutation.isPending}
                onClick={() => runAction("restart")}
              >
                <RotateCw aria-hidden="true" />
                {t("whatsapp.actions.restart")}
              </Button>
              {selected.status === "WORKING" && (
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={actionMutation.isPending}
                  onClick={() => runAction("disconnect")}
                >
                  <LogOut aria-hidden="true" />
                  {t("whatsapp.actions.disconnect")}
                </Button>
              )}
              <Button
                type="button"
                variant="destructive"
                size="sm"
                disabled={deleteMutation.isPending}
                onClick={() => setConfirmDelete(true)}
              >
                <Trash2 aria-hidden="true" />
                {t("whatsapp.actions.delete")}
              </Button>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            {(actionMutation.isError || deleteMutation.isError) && (
              <div role="alert" className="rounded-lg border border-destructive/30 bg-destructive/10 p-3 text-sm text-destructive">
                {apiErrorMessage(actionMutation.error ?? deleteMutation.error, t("whatsapp.actionError"))}
              </div>
            )}
            {selected.last_error && (
              <p role="alert" className="rounded-lg border border-destructive/30 bg-destructive/10 p-3 text-sm text-destructive">
                {selected.last_error}
              </p>
            )}
            {selected.status === "STARTING" && (
              <div className="flex items-center gap-3 rounded-lg border border-border bg-muted/40 p-4 text-sm text-muted-foreground">
                <Loader2 className="size-4 animate-spin" aria-hidden="true" />
                {t("whatsapp.startingHint")}
              </div>
            )}
            {needsQr && (
              <div className="flex flex-col items-center gap-6 rounded-lg border border-border bg-muted/30 p-5 md:flex-row md:items-start">
                <div className="flex flex-col items-center gap-2">
                  <div className="flex size-60 items-center justify-center rounded-lg border border-border bg-white p-3">
                    {qrLoading ? (
                      <Loader2 className="size-8 animate-spin text-muted-foreground" aria-hidden="true" />
                    ) : qrError || !qr?.qr_data_uri ? (
                      <div className="flex flex-col items-center gap-2 text-center text-xs text-muted-foreground">
                        <QrCode className="size-8" aria-hidden="true" />
                        <span>{t("whatsapp.qrUnavailable")}</span>
                      </div>
                    ) : (
                      <img src={qr.qr_data_uri} alt={t("whatsapp.qrAlt")} className="size-full object-contain" />
                    )}
                  </div>
                  <Button type="button" variant="ghost" size="sm" onClick={() => refetchQr()} disabled={qrFetching}>
                    <RefreshCw className={cn("size-3.5", qrFetching && "animate-spin")} aria-hidden="true" />
                    {t("whatsapp.actions.refreshQr")}
                  </Button>
                </div>
                <div className="space-y-3 text-sm">
                  <div className="flex items-center gap-2 font-medium">
                    <Smartphone className="size-4" aria-hidden="true" />
                    {t("whatsapp.qrTitle")}
                  </div>
                  <ol className="list-inside list-decimal space-y-1.5 text-muted-foreground">
                    <li>{t("whatsapp.qrStep1")}</li>
                    <li>{t("whatsapp.qrStep2")}</li>
                    <li>{t("whatsapp.qrStep3")}</li>
                  </ol>
                  <p className="text-xs text-muted-foreground">{t("whatsapp.qrAutoHint")}</p>
                </div>
              </div>
            )}
            {selected.status === "WORKING" && (
              <div className="space-y-4">
                <div className="flex flex-col gap-2 rounded-lg border border-success/30 bg-success/10 p-4 text-sm sm:flex-row sm:items-center sm:justify-between">
                  <div className="flex items-center gap-2">
                    <CheckCircle2 className="size-4 shrink-0 text-success" aria-hidden="true" />
                    <span>{t("whatsapp.connectedTitle")}</span>
                  </div>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={syncMutation.isPending}
                    onClick={() => syncMutation.mutate(20)}
                  >
                    {syncMutation.isPending ? (
                      <Loader2 className="animate-spin" aria-hidden="true" />
                    ) : (
                      <RefreshCw aria-hidden="true" />
                    )}
                    {t("whatsapp.actions.syncChats")}
                  </Button>
                </div>
                {syncMutation.isError && (
                  <p role="alert" className="rounded-lg border border-destructive/30 bg-destructive/10 p-3 text-sm text-destructive">
                    {t("whatsapp.syncError")}
                  </p>
                )}
                {syncMutation.data && (
                  <div className="space-y-3">
                    <p className="text-xs text-muted-foreground">
                      {t("whatsapp.syncedSummary", {
                        chats: syncMutation.data.fetched_chats,
                        messages: syncMutation.data.synced_messages,
                      })}
                    </p>
                    <div className="flex items-center justify-between gap-3">
                      <h3 className="text-sm font-medium">{t("whatsapp.recentChatsTitle")}</h3>
                      <Link to="/conversations?channel=whatsapp-waha" className="text-xs font-medium text-foreground underline-offset-4 hover:underline">
                        {t("whatsapp.viewAllConversations")}
                      </Link>
                    </div>
                    {syncMutation.data.chats.length ? (
                      <div className="divide-y divide-border rounded-lg border border-border">
                        {syncMutation.data.chats.map((chat) => (
                          <Link key={chat.contact_id} to={`/conversations/${chat.contact_id}`} className="flex items-center justify-between gap-4 p-3 transition-colors hover:bg-muted/40">
                            <div className="min-w-0 space-y-0.5">
                              <p className="truncate text-sm font-medium">
                                {chat.display_name || chat.wa_id || chat.external_id}
                              </p>
                              <p className="truncate text-xs text-muted-foreground">
                                {chat.last_message?.text || t("conversations.noMessages")}
                              </p>
                            </div>
                            <div className="flex shrink-0 items-center gap-2 text-xs text-muted-foreground">
                              <MessageSquare className="size-3.5" aria-hidden="true" />
                              {t("conversations.messages", { count: chat.message_count })}
                            </div>
                          </Link>
                        ))}
                      </div>
                    ) : (
                      <p className="py-3 text-sm text-muted-foreground">{t("whatsapp.noRecentChats")}</p>
                    )}
                  </div>
                )}
              </div>
            )}
          </CardContent>
        </Card>
      )}

      <ConfirmDialog
        open={confirmDelete}
        onOpenChange={setConfirmDelete}
        title={t("whatsapp.deleteTitle")}
        description={t("whatsapp.deleteDescription")}
        confirmLabel={t("whatsapp.actions.delete")}
        onConfirm={deleteSelected}
        isLoading={deleteMutation.isPending}
        variant="destructive"
      />
    </div>
  )
}
