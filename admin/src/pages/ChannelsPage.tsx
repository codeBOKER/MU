import { useState, type Dispatch, type SetStateAction } from "react"
import {
  ArrowLeft,
  Cloud,
  MessageCircle,
  QrCode,
  Send,
} from "lucide-react"
import { useTranslation } from "react-i18next"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import {
  ChannelEnvironmentForm,
  type ChannelEnvField,
} from "@/components/channels/ChannelEnvironmentForm"
import { WhatsAppWahaPanel } from "@/components/waha/WhatsAppWahaPanel"
import { cn } from "@/lib/utils"

type ChannelId = "whatsapp-cloud" | "whatsapp-waha" | "telegram"

const CHANNELS = [
  {
    id: "whatsapp-cloud",
    titleKey: "channels.options.whatsappCloud.title",
    descriptionKey: "channels.options.whatsappCloud.description",
    icon: Cloud,
  },
  {
    id: "whatsapp-waha",
    titleKey: "channels.options.whatsappWaha.title",
    descriptionKey: "channels.options.whatsappWaha.description",
    icon: QrCode,
  },
  {
    id: "telegram",
    titleKey: "channels.options.telegram.title",
    descriptionKey: "channels.options.telegram.description",
    icon: Send,
  },
] as const

export function ChannelsPage() {
  const { t } = useTranslation()
  const [selectedChannel, setSelectedChannel] = useState<ChannelId | null>(null)
  const [cloudValues, setCloudValues] = useState<Record<string, string>>({})
  const [wahaValues, setWahaValues] = useState<Record<string, string>>({
    WAHA_BASE_URL: "http://waha:3000",
    WAHA_SESSION: "default",
  })
  const [telegramValues, setTelegramValues] = useState<Record<string, string>>({})

  const updateValues = (
    setter: Dispatch<SetStateAction<Record<string, string>>>
  ) =>
    (key: string, value: string) =>
      setter((current) => ({ ...current, [key]: value }))

  const cloudFields: ChannelEnvField[] = [
    {
      key: "WA_PHONE_ID",
      label: t("channels.whatsapp.phoneNumberId"),
      description: t("channels.whatsapp.phoneNumberIdHelp"),
      required: true,
    },
    {
      key: "WA_TOKEN",
      label: t("channels.whatsapp.accessToken"),
      description: t("channels.whatsapp.accessTokenHelp"),
      secret: true,
      required: true,
    },
    {
      key: "WA_VERIFY_TOKEN",
      label: t("channels.whatsapp.verifyToken"),
      description: t("channels.whatsapp.verifyTokenHelp"),
      secret: true,
      required: true,
    },
    {
      key: "WA_APP_ID",
      label: t("channels.whatsapp.appId"),
      required: true,
    },
    {
      key: "WA_APP_SECRET",
      label: t("channels.whatsapp.appSecret"),
      secret: true,
      required: true,
    },
    {
      key: "WA_WABA_ID",
      label: t("channels.whatsapp.businessAccountId"),
    },
    {
      key: "WA_CALLBACK_URL",
      label: t("channels.whatsapp.callbackUrl"),
      placeholder: t("channels.whatsapp.callbackPlaceholder"),
    },
  ]

  const wahaFields: ChannelEnvField[] = [
    {
      key: "WAHA_BASE_URL",
      label: t("channels.waha.baseUrl"),
      required: true,
      placeholder: "http://waha:3000",
    },
    {
      key: "WAHA_API_KEY",
      label: t("channels.waha.apiKey"),
      secret: true,
      required: true,
    },
    {
      key: "WAHA_SESSION",
      label: t("channels.waha.session"),
      placeholder: "default",
    },
    {
      key: "WAHA_WEBHOOK_HMAC_KEY",
      label: t("channels.waha.webhookSecret"),
      secret: true,
    },
  ]

  const telegramFields: ChannelEnvField[] = [
    {
      key: "TELEGRAM_BOT_TOKEN",
      label: t("channels.telegram.botToken"),
      description: t("channels.telegram.botTokenHelp"),
      secret: true,
      required: true,
    },
  ]

  const activeChannel = CHANNELS.find((channel) => channel.id === selectedChannel)

  return (
    <div className="mx-auto w-full max-w-5xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">{t("channels.title")}</h1>
        <p className="text-sm text-muted-foreground">{t("channels.subtitle")}</p>
      </div>

      <div
        role="group"
        aria-label={t("channels.chooseChannel")}
        className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3"
      >
        {CHANNELS.map((channel) => {
          const Icon = channel.icon
          const selected = selectedChannel === channel.id
          return (
            <button
              key={channel.id}
              type="button"
              aria-pressed={selected}
              onClick={() => setSelectedChannel(channel.id)}
              className="rounded-lg text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
            >
              <Card
                className={cn(
                  "h-full min-h-40 transition-colors hover:border-foreground/30",
                  selected && "border-brand ring-2 ring-brand/30"
                )}
              >
                <CardHeader className="h-full justify-between gap-5">
                  <span
                    className={cn(
                      "flex size-11 items-center justify-center rounded-lg",
                      selected
                        ? "bg-brand text-brand-foreground"
                        : "bg-muted text-foreground"
                    )}
                  >
                    <Icon className="size-5" aria-hidden="true" />
                  </span>
                  <div className="space-y-1">
                    <CardTitle className="text-base">{t(channel.titleKey)}</CardTitle>
                    <CardDescription>{t(channel.descriptionKey)}</CardDescription>
                  </div>
                </CardHeader>
              </Card>
            </button>
          )
        })}
      </div>

      {activeChannel && (
        <section aria-live="polite" className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <span className="flex size-9 items-center justify-center rounded-lg bg-brand/15 text-foreground">
                {activeChannel.id === "whatsapp-waha" ? (
                  <QrCode className="size-4" aria-hidden="true" />
                ) : activeChannel.id === "telegram" ? (
                  <Send className="size-4" aria-hidden="true" />
                ) : (
                  <MessageCircle className="size-4" aria-hidden="true" />
                )}
              </span>
              <h2 className="text-lg font-semibold">{t(activeChannel.titleKey)}</h2>
            </div>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => setSelectedChannel(null)}
            >
              <ArrowLeft className="size-4" aria-hidden="true" />
              {t("channels.chooseAnother")}
            </Button>
          </div>

          {selectedChannel === "whatsapp-cloud" && (
            <ChannelEnvironmentForm
              title={t("channels.whatsapp.configTitle")}
              description={t("channels.whatsapp.configDescription")}
              destination={t("channels.whatsapp.destination")}
              fields={cloudFields}
              values={cloudValues}
              onChange={updateValues(setCloudValues)}
            />
          )}

          {selectedChannel === "whatsapp-waha" && (
            <div className="space-y-4">
              <ChannelEnvironmentForm
                title={t("channels.waha.configTitle")}
                description={t("channels.waha.configDescription")}
                destination={t("channels.waha.destination")}
                fields={wahaFields}
                values={wahaValues}
                onChange={updateValues(setWahaValues)}
              />
              <WhatsAppWahaPanel />
            </div>
          )}

          {selectedChannel === "telegram" && (
            <div className="space-y-4">
              <ChannelEnvironmentForm
                title={t("channels.telegram.configTitle")}
                description={t("channels.telegram.configDescription")}
                destination={t("channels.telegram.destination")}
                fields={telegramFields}
                values={telegramValues}
                onChange={updateValues(setTelegramValues)}
              />
              <p className="rounded-lg border border-border bg-muted/40 p-4 text-sm text-muted-foreground">
                {t("channels.telegram.gatewayNote")}
              </p>
            </div>
          )}
        </section>
      )}
    </div>
  )
}
