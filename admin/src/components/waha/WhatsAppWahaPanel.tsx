import { useEffect, useRef } from "react"
import { Link } from "react-router-dom"
import { useTranslation } from "react-i18next"
import {
  CheckCircle2,
  Loader2,
  LogOut,
  MessageSquare,
  QrCode,
  RefreshCw,
  RotateCw,
  Smartphone,
  WifiOff,
} from "lucide-react"
import { SiWhatsapp } from "react-icons/si"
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
  useWahaLogout,
  useWahaQr,
  useWahaRestart,
  useWahaStart,
  useWahaStatus,
  useWahaSyncChats,
} from "@/hooks/useWaha"
import { cn } from "@/lib/utils"
import type { WahaSessionStatus } from "@/types/api"

const DEFAULT_SYNC_LIMIT = 20

function statusBadgeMeta(status: WahaSessionStatus) {
  switch (status) {
    case "WORKING":
      return {
        key: "whatsapp.status.working",
        className: "border-success/40 bg-success/15 text-foreground",
      }
    case "SCAN_QR_CODE":
      return {
        key: "whatsapp.status.scanQr",
        className: "border-brand/50 bg-brand/15 text-foreground",
      }
    case "STARTING":
      return {
        key: "whatsapp.status.starting",
        className: "border-warning/40 bg-warning/15 text-foreground",
      }
    case "FAILED":
      return {
        key: "whatsapp.status.failed",
        className: "border-destructive/40 bg-destructive/15 text-destructive",
      }
    case "UNCONFIGURED":
      return {
        key: "whatsapp.status.unconfigured",
        className: "border-border bg-muted text-muted-foreground",
      }
    case "UNREACHABLE":
      return {
        key: "whatsapp.status.unreachable",
        className: "border-destructive/40 bg-destructive/15 text-destructive",
      }
    case "STOPPED":
    default:
      return {
        key: "whatsapp.status.stopped",
        className: "border-border bg-muted text-muted-foreground",
      }
  }
}

export function WhatsAppWahaPanel() {
  const { t } = useTranslation()
  const { data: statusData, isLoading, refetch: refetchStatus } = useWahaStatus()
  const status = statusData?.status ?? "STOPPED"
  const needsQr = status === "SCAN_QR_CODE"
  const isWorking = status === "WORKING"

  const {
    data: qrData,
    isLoading: isQrLoading,
    isFetching: isQrFetching,
    isError: isQrError,
    refetch: refetchQr,
  } = useWahaQr(needsQr)

  const startMutation = useWahaStart()
  const restartMutation = useWahaRestart()
  const logoutMutation = useWahaLogout()
  const syncChatsMutation = useWahaSyncChats()
  const { mutate: syncChats } = syncChatsMutation

  const prevStatusRef = useRef<WahaSessionStatus | null>(null)
  const autoSyncedRef = useRef(false)

  useEffect(() => {
    if (!statusData) return
    const prev = prevStatusRef.current
    prevStatusRef.current = statusData.status

    if (statusData.status !== "WORKING") {
      autoSyncedRef.current = false
      return
    }

    const transitionedToWorking = prev !== null && prev !== "WORKING"
    if (transitionedToWorking || !autoSyncedRef.current) {
      autoSyncedRef.current = true
      syncChats(DEFAULT_SYNC_LIMIT)
    }
  }, [statusData, syncChats])

  const badge = statusBadgeMeta(status)
  const isBusy =
    startMutation.isPending || restartMutation.isPending || logoutMutation.isPending
  const syncedData = syncChatsMutation.data
  const meLabel =
    statusData?.me?.pushName ||
    (typeof statusData?.me?.id === "string"
      ? statusData.me.id.replace(/@.+$/, "")
      : null)

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="flex items-start gap-3">
            <span className="flex size-10 shrink-0 items-center justify-center rounded-lg bg-brand/15 text-foreground">
              <SiWhatsapp className="size-5" aria-hidden="true" />
            </span>
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <CardTitle className="text-base">{t("whatsapp.sessionTitle")}</CardTitle>
                <Badge variant="outline" className={cn("font-medium", badge.className)}>
                  {t(badge.key)}
                </Badge>
              </div>
              <CardDescription>{t("whatsapp.sessionDescription")}</CardDescription>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => refetchStatus()}
              disabled={isLoading || isBusy}
            >
              <RefreshCw className="size-4" aria-hidden="true" />
              {t("whatsapp.actions.refresh")}
            </Button>

            {(status === "STOPPED" || status === "FAILED") && statusData?.configured && (
              <Button
                type="button"
                size="sm"
                onClick={() => startMutation.mutate()}
                disabled={isBusy}
              >
                <QrCode className="size-4" aria-hidden="true" />
                {t("whatsapp.actions.connect")}
              </Button>
            )}

            {(status === "STARTING" || status === "SCAN_QR_CODE") && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => restartMutation.mutate()}
                disabled={isBusy}
              >
                <RotateCw className="size-4" aria-hidden="true" />
                {t("whatsapp.actions.restart")}
              </Button>
            )}

            {isWorking && (
              <>
                <Button
                  type="button"
                  size="sm"
                  onClick={() => syncChats(DEFAULT_SYNC_LIMIT)}
                  disabled={syncChatsMutation.isPending || isBusy}
                >
                  {syncChatsMutation.isPending ? (
                    <Loader2 className="size-4 animate-spin" aria-hidden="true" />
                  ) : (
                    <RefreshCw className="size-4" aria-hidden="true" />
                  )}
                  {t("whatsapp.actions.syncChats")}
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => logoutMutation.mutate()}
                  disabled={isBusy}
                  className="text-destructive hover:bg-destructive/10 hover:text-destructive"
                >
                  <LogOut className="size-4" aria-hidden="true" />
                  {t("whatsapp.actions.logout")}
                </Button>
              </>
            )}
          </div>
        </CardHeader>

        <CardContent className="space-y-4">
          {isLoading ? (
            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <Loader2 className="size-4 animate-spin" aria-hidden="true" />
              <span>{t("common.loading")}</span>
            </div>
          ) : !statusData?.configured ? (
            <div className="flex items-start gap-3 rounded-lg border border-border bg-muted/40 p-4 text-sm text-muted-foreground">
              <WifiOff className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
              <div className="space-y-1">
                <p className="font-medium text-foreground">
                  {t("whatsapp.unconfiguredTitle")}
                </p>
                <p>{t("whatsapp.unconfiguredDescription")}</p>
              </div>
            </div>
          ) : !statusData?.reachable ? (
            <div className="flex items-start gap-3 rounded-lg border border-destructive/30 bg-destructive/10 p-4 text-sm">
              <WifiOff
                className="mt-0.5 size-4 shrink-0 text-destructive"
                aria-hidden="true"
              />
              <div className="space-y-1">
                <p className="font-medium text-destructive">
                  {t("whatsapp.unreachableTitle")}
                </p>
                <p className="text-muted-foreground">
                  {statusData.error || t("whatsapp.unreachableDescription")}
                </p>
              </div>
            </div>
          ) : null}

          {(startMutation.isError ||
            restartMutation.isError ||
            logoutMutation.isError) && (
            <div className="rounded-lg border border-destructive/30 bg-destructive/10 p-3 text-sm text-destructive">
              {t("whatsapp.actionError")}
            </div>
          )}

          {status === "STARTING" && (
            <div className="flex items-center gap-3 rounded-lg border border-border bg-muted/40 p-4 text-sm text-muted-foreground">
              <Loader2 className="size-4 animate-spin text-foreground" aria-hidden="true" />
              <span>{t("whatsapp.startingHint")}</span>
            </div>
          )}

          {needsQr && (
            <div className="flex flex-col items-center gap-6 rounded-lg border border-border bg-muted/30 p-6 md:flex-row md:items-start">
              <div className="flex flex-col items-center gap-2">
                <div className="flex size-60 items-center justify-center rounded-lg border border-border bg-white p-3">
                  {isQrLoading ? (
                    <Loader2
                      className="size-8 animate-spin text-muted-foreground"
                      aria-hidden="true"
                    />
                  ) : isQrError || !qrData?.qr_data_uri ? (
                    <div className="flex flex-col items-center gap-2 text-center text-xs text-muted-foreground">
                      <QrCode className="size-8" aria-hidden="true" />
                      <span>{t("whatsapp.qrUnavailable")}</span>
                    </div>
                  ) : (
                    <img
                      src={qrData.qr_data_uri}
                      alt={t("whatsapp.qrAlt")}
                      className="size-full object-contain"
                    />
                  )}
                </div>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => refetchQr()}
                  disabled={isQrFetching}
                >
                  <RefreshCw
                    className={cn("size-3.5", isQrFetching && "animate-spin")}
                    aria-hidden="true"
                  />
                  {t("whatsapp.actions.refreshQr")}
                </Button>
              </div>

              <div className="space-y-3 text-sm">
                <div className="flex items-center gap-2 font-medium text-foreground">
                  <Smartphone className="size-4" aria-hidden="true" />
                  <span>{t("whatsapp.qrTitle")}</span>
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

          {isWorking && (
            <div className="flex flex-col gap-2 rounded-lg border border-success/30 bg-success/10 p-4 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex items-center gap-2.5 text-sm">
                <CheckCircle2 className="size-4 shrink-0 text-success" aria-hidden="true" />
                <div>
                  <p className="font-medium text-foreground">
                    {t("whatsapp.connectedTitle")}
                  </p>
                  {meLabel && (
                    <p className="text-xs text-muted-foreground">
                      {t("whatsapp.connectedAccount", { account: meLabel })}
                    </p>
                  )}
                </div>
              </div>
              {syncedData && (
                <p className="text-xs text-muted-foreground">
                  {t("whatsapp.syncedSummary", {
                    chats: syncedData.fetched_chats,
                    messages: syncedData.synced_messages,
                  })}
                </p>
              )}
            </div>
          )}
        </CardContent>
      </Card>

      {isWorking && (
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0">
            <div className="space-y-1">
              <CardTitle className="text-base">{t("whatsapp.recentChatsTitle")}</CardTitle>
              <CardDescription>{t("whatsapp.recentChatsDescription")}</CardDescription>
            </div>
            <Link
              to="/conversations?channel=whatsapp-waha"
              className="text-xs font-medium text-foreground underline-offset-4 hover:underline"
            >
              {t("whatsapp.viewAllConversations")}
            </Link>
          </CardHeader>
          <CardContent>
            {syncChatsMutation.isPending && !syncedData ? (
              <div className="flex items-center gap-2 py-4 text-sm text-muted-foreground">
                <Loader2 className="size-4 animate-spin" aria-hidden="true" />
                <span>{t("whatsapp.syncingChats")}</span>
              </div>
            ) : syncChatsMutation.isError ? (
              <div className="rounded-lg border border-destructive/30 bg-destructive/10 p-3 text-sm text-destructive">
                {t("whatsapp.syncError")}
              </div>
            ) : !syncedData?.chats.length ? (
              <p className="py-4 text-sm text-muted-foreground">
                {t("whatsapp.noRecentChats")}
              </p>
            ) : (
              <div className="divide-y divide-border rounded-lg border border-border">
                {syncedData.chats.map((chat) => (
                  <Link
                    key={chat.contact_id}
                    to={`/conversations/${chat.contact_id}`}
                    className="flex items-center justify-between gap-4 p-3 transition-colors hover:bg-muted/40"
                  >
                    <div className="min-w-0 space-y-0.5">
                      <div className="flex items-center gap-2">
                        <p className="truncate text-sm font-medium text-foreground">
                          {chat.display_name || chat.wa_id || chat.external_id}
                        </p>
                        {chat.wa_id && chat.display_name && (
                          <span className="font-mono text-xs text-muted-foreground">
                            +{chat.wa_id}
                          </span>
                        )}
                      </div>
                      <p className="truncate text-xs text-muted-foreground">
                        {chat.last_message?.text ||
                          (chat.last_message
                            ? t(`conversations.type.${chat.last_message.type}`, {
                                defaultValue: chat.last_message.type,
                              })
                            : t("conversations.noMessages"))}
                      </p>
                    </div>
                    <div className="flex shrink-0 items-center gap-2 text-xs text-muted-foreground">
                      <MessageSquare className="size-3.5" aria-hidden="true" />
                      <span>
                        {t("conversations.messages", { count: chat.message_count })}
                      </span>
                    </div>
                  </Link>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  )
}
