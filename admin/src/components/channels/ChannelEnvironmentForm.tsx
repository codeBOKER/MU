import { Copy } from "lucide-react"
import { useTranslation } from "react-i18next"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"

export interface ChannelEnvField {
  key: string
  label: string
  description?: string
  secret?: boolean
  required?: boolean
  placeholder?: string
}

interface ChannelEnvironmentFormProps {
  title: string
  description: string
  destination: string
  fields: ChannelEnvField[]
  values: Record<string, string>
  onChange: (key: string, value: string) => void
}

export function ChannelEnvironmentForm({
  title,
  description,
  destination,
  fields,
  values,
  onChange,
}: ChannelEnvironmentFormProps) {
  const { t } = useTranslation()
  const missingRequired = fields.some(
    (field) => field.required && !values[field.key]?.trim()
  )

  const copyEnvironment = async () => {
    const lines = fields
      .filter((field) => values[field.key]?.trim())
      .map((field) => `${field.key}=${values[field.key].trim()}`)

    try {
      await navigator.clipboard.writeText(lines.join("\n"))
      toast.success(t("channels.environment.copied"))
    } catch {
      toast.error(t("channels.environment.copyError"))
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">{title}</CardTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-5">
        <div className="grid gap-4 sm:grid-cols-2">
          {fields.map((field) => (
            <div key={field.key} className="space-y-2">
              <Label htmlFor={`channel-${field.key}`}>
                {field.label}
                {field.required ? " *" : ""}
              </Label>
              <Input
                id={`channel-${field.key}`}
                type={field.secret ? "password" : "text"}
                autoComplete={field.secret ? "new-password" : undefined}
                value={values[field.key] ?? ""}
                placeholder={field.placeholder}
                onChange={(event) => onChange(field.key, event.target.value)}
              />
              {field.description && (
                <p className="text-xs text-muted-foreground">{field.description}</p>
              )}
            </div>
          ))}
        </div>

        <div className="flex flex-col gap-3 border-t border-border pt-4 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-xs text-muted-foreground">
            {t("channels.environment.destination", { destination })}
          </p>
          <Button
            type="button"
            variant="outline"
            onClick={copyEnvironment}
            disabled={missingRequired || !fields.some((field) => values[field.key]?.trim())}
            className="shrink-0"
          >
            <Copy className="size-4" aria-hidden="true" />
            {t("channels.environment.copy")}
          </Button>
        </div>
      </CardContent>
    </Card>
  )
}
