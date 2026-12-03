import { useTranslation } from "react-i18next"
import { ExternalLink, FileText, Image as ImageIcon, Mic, Video } from "lucide-react"
import { useMediaUrl } from "@/hooks/useMediaUrl"
import type { MessageItem } from "@/types/api"

/**
 * Renders a message's stored media (ADR-003): inline <img> for images,
 * <audio controls> for audio, an "open file" link for anything else.
 * Fetches a local data URI or short-lived S3 URL via the JWT'd media endpoint
 * — <img src> can't send Authorization headers, so the hook does.
 * When media wasn't persisted or fails to load, renders a compact
 * placeholder badge so media-only bubbles never appear empty.
 */
const MEDIA_TYPES = new Set(["audio", "image", "video", "document"])

export function MessageMedia({ message }: { message: MessageItem }) {
  const { t } = useTranslation()
  const { data, isLoading, isError } = useMediaUrl(message.id, message.has_media)

  if (!MEDIA_TYPES.has(message.type) && !message.has_media) {
    return null
  }

  if (!message.has_media || isError) {
    const icon =
      message.type === "audio" ? (
        <Mic className="h-3.5 w-3.5 shrink-0" />
      ) : message.type === "image" ? (
        <ImageIcon className="h-3.5 w-3.5 shrink-0" />
      ) : message.type === "video" ? (
        <Video className="h-3.5 w-3.5 shrink-0" />
      ) : (
        <FileText className="h-3.5 w-3.5 shrink-0" />
      )

    const label =
      message.type === "audio"
        ? t("conversations.voiceMessage")
        : t(`conversations.type.${message.type}`, { defaultValue: message.type })

    return (
      <div className="my-1 flex items-center gap-1.5 rounded-md border border-border/50 bg-background/40 px-2.5 py-1.5 text-xs text-muted-foreground">
        {icon}
        <span className="font-medium text-foreground/80">{label}</span>
        <span>·</span>
        <span>{t("conversations.mediaUnavailable")}</span>
      </div>
    )
  }

  if (isLoading || !data) {
    return (
      <div className="my-1 h-24 w-40 animate-pulse rounded-md bg-foreground/10" />
    )
  }

  if (message.type === "image") {
    return (
      <a href={data.url} target="_blank" rel="noreferrer" className="block">
        <img
          src={data.url}
          alt={t("conversations.mediaImageAlt")}
          className="my-1 max-h-64 max-w-full rounded-md object-contain"
          loading="lazy"
        />
      </a>
    )
  }

  if (message.type === "audio") {
    return <audio controls src={data.url} className="my-1 w-60 max-w-full" />
  }

  return (
    <a
      href={data.url}
      target="_blank"
      rel="noreferrer"
      className="my-1 flex items-center gap-1 text-xs underline underline-offset-2"
    >
      <ExternalLink className="h-3 w-3" />
      {typeof message.meta.filename === "string"
        ? message.meta.filename
        : t("conversations.mediaOpen")}
    </a>
  )
}
