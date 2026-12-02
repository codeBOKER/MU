import { Link } from "react-router-dom"
import { useTranslation } from "react-i18next"
import { Bot, Palette } from "lucide-react"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"

export function AssistantSetupPage() {
  const { t } = useTranslation()

  const choices = [
    {
      title: t("setup.agentsTitle"),
      description: t("setup.agentsDescription"),
      href: "/agents",
      icon: Bot,
    },
    {
      title: t("setup.personasTitle"),
      description: t("setup.personasDescription"),
      href: "/personas",
      icon: Palette,
    },
  ]

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">{t("setup.title")}</h1>
        <p className="text-muted-foreground">{t("setup.subtitle")}</p>
      </div>

      <div className="grid gap-5 md:grid-cols-2">
        {choices.map((choice) => (
          <Link key={choice.href} to={choice.href} className="group">
            <Card className="h-full min-h-64 transition-colors group-hover:border-primary/50 group-focus-visible:ring-2 group-focus-visible:ring-ring">
              <CardHeader className="space-y-4">
                <choice.icon className="size-10 text-primary" aria-hidden="true" />
                <CardTitle className="text-xl">{choice.title}</CardTitle>
              </CardHeader>
              <CardContent>
                <p className="text-sm leading-relaxed text-muted-foreground">{choice.description}</p>
              </CardContent>
            </Card>
          </Link>
        ))}
      </div>
    </div>
  )
}
