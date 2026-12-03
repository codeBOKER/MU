import { Link, useLocation } from "react-router-dom"
import { useTranslation } from "react-i18next"
import {
  BookOpen,
  Bot,
  LayoutDashboard,
  Library,
  MessageSquare,
  Radio,
  Settings,
  UserPlus,
} from "lucide-react"
import { useContacts } from "@/hooks/useContacts"
import { HalaMark } from "@/components/brand/HalaMark"
import { cn } from "@/lib/utils"

const navigation = [
  { key: "nav.dashboard", href: "/", icon: LayoutDashboard },
  { key: "nav.agentPersonaSetup", href: "/assistant-setup", icon: Bot },
  { key: "nav.faq", href: "/faq", icon: BookOpen },
  { key: "nav.knowledge", href: "/knowledge", icon: Library },
  { key: "nav.conversations", href: "/conversations", icon: MessageSquare },
  { key: "nav.leads", href: "/leads", icon: UserPlus },
  { key: "nav.channels", href: "/channels", icon: Radio },
]

interface SidebarProps {
  expanded: boolean
  mobile: boolean
  open: boolean
  hoverEnabled: boolean
  onExpand: () => void
  onCollapse: () => void
  onNavigate: () => void
}

export function Sidebar({
  expanded,
  mobile,
  open,
  hoverEnabled,
  onExpand,
  onCollapse,
  onNavigate,
}: SidebarProps) {
  const { t, i18n } = useTranslation()
  const location = useLocation()
  // Waiting-for-human badge on the conversations entry (polls, ADR-004).
  const { data: humanCount } = useContacts({ mode: "human", limit: 1 }, { poll: "badge" })
  const isExpanded = mobile ? open : expanded
  const isRtl = i18n.dir() === "rtl"

  const linkClass = (active: boolean) =>
    cn(
      "group/link flex h-10 items-center overflow-hidden rounded-md text-sm font-medium transition-colors duration-150",
      isExpanded ? "gap-3 px-3" : "justify-center px-0",
      active
        ? "bg-sidebar-accent text-sidebar-accent-foreground"
        : "text-sidebar-foreground hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
    )

  return (
    <>
      {mobile && open && (
        <button
          type="button"
          aria-label={t("common.close")}
          className="fixed inset-0 z-40 cursor-default bg-black/40 md:hidden"
          onClick={onCollapse}
        />
      )}
      <aside
        aria-label={t("nav.navigation")}
        id="admin-sidebar"
        aria-hidden={mobile && !open}
        inert={mobile && !open}
        onMouseEnter={hoverEnabled ? onExpand : undefined}
        onMouseLeave={hoverEnabled ? onCollapse : undefined}
        onFocusCapture={hoverEnabled ? onExpand : undefined}
        onBlurCapture={(event) => {
          if (
            hoverEnabled &&
            !event.currentTarget.contains(event.relatedTarget as Node | null)
          ) {
            onCollapse()
          }
        }}
        className={cn(
          "z-50 flex h-dvh shrink-0 flex-col overflow-hidden border-e border-sidebar-border bg-sidebar transition-[width,transform] duration-180 ease-out motion-reduce:transition-none",
          mobile
            ? cn(
                "fixed inset-y-0 start-0 w-50 md:hidden",
                open
                  ? "translate-x-0"
                  : isRtl
                    ? "translate-x-full"
                    : "-translate-x-full"
              )
            : cn("relative hidden md:flex", expanded ? "w-50" : "w-16")
        )}
      >
        <div
          className={cn(
            "relative flex h-14 w-full shrink-0 items-center border-b border-sidebar-border transition-[padding] duration-200",
            isExpanded ? "px-3" : "justify-center px-2"
          )}
        >
          <div
            className={cn(
              "flex h-full w-full min-w-0 items-center",
              isExpanded ? "justify-start" : "justify-center"
            )}
          >
            <HalaMark
              variant={isExpanded ? "maximized" : "regular"}
              className={cn(
                "transition-[width,height,opacity,transform] duration-200 ease-out motion-reduce:transition-none",
                isExpanded ? "size-11" : "size-10"
              )}
              label={isExpanded ? undefined : "hala"}
            />
            <span
              aria-hidden={!isExpanded}
              className={cn(
                "overflow-hidden whitespace-nowrap text-2xl font-semibold tracking-wide text-primary transition-[max-width,opacity,transform] duration-200 ease-out motion-reduce:transition-none",
                isExpanded ? "max-w-24 translate-x-0 opacity-100" : "max-w-0 -translate-x-1 opacity-0"
              )}
            >
              hala
            </span>
          </div>
        </div>

        <nav className="flex min-h-0 flex-1 flex-col gap-1 overflow-x-hidden overflow-y-auto p-2">
          <div className="flex flex-1 flex-col gap-1">
            {navigation.map((item) => {
              const label = t(item.key)
              const isActive =
                item.href === "/"
                  ? location.pathname === "/"
                  : item.href === "/assistant-setup"
                    ? ["/assistant-setup", "/agents", "/personas"].some((path) =>
                        location.pathname.startsWith(path)
                      )
                  : location.pathname.startsWith(item.href)

              return (
                <Link
                  key={item.key}
                  to={item.href}
                  onClick={onNavigate}
                  aria-label={label}
                  aria-current={isActive ? "page" : undefined}
                  title={isExpanded ? undefined : label}
                  className={linkClass(isActive)}
                >
                  <item.icon className="size-4 shrink-0" aria-hidden="true" />
                  <span
                    aria-hidden={!isExpanded}
                    className={cn(
                      "min-w-0 overflow-hidden whitespace-nowrap transition-[max-width,opacity,transform] duration-200 ease-out motion-reduce:transition-none",
                      isExpanded
                        ? "max-w-[11rem] translate-x-0 opacity-100"
                        : "max-w-0 -translate-x-1 opacity-0"
                    )}
                  >
                    {label}
                  </span>
                  {item.href === "/conversations" && (humanCount?.total ?? 0) > 0 && (
                    <span
                      aria-label={t("conversations.filterHuman")}
                      className={cn(
                        "rounded-full bg-destructive px-2 py-0.5 text-xs font-semibold text-destructive-foreground",
                        isExpanded ? "ms-auto" : "absolute end-1 top-1 size-2 p-0"
                      )}
                    >
                      {isExpanded ? humanCount?.total : null}
                    </span>
                  )}
                </Link>
              )
            })}
          </div>

          <div className="border-t border-sidebar-border pt-2">
            {(() => {
              const label = t("nav.settings")
              const isActive = location.pathname.startsWith("/settings")
              return (
                <Link
                  to="/settings"
                  onClick={onNavigate}
                  aria-label={label}
                  aria-current={isActive ? "page" : undefined}
                  title={isExpanded ? undefined : label}
                  className={linkClass(isActive)}
                >
                  <Settings className="size-4 shrink-0" aria-hidden="true" />
                  <span
                    aria-hidden={!isExpanded}
                    className={cn(
                      "min-w-0 overflow-hidden whitespace-nowrap transition-[max-width,opacity,transform] duration-200 ease-out motion-reduce:transition-none",
                      isExpanded
                        ? "max-w-[11rem] translate-x-0 opacity-100"
                        : "max-w-0 -translate-x-1 opacity-0"
                    )}
                  >
                    {label}
                  </span>
                </Link>
              )
            })()}
          </div>
        </nav>
      </aside>
    </>
  )
}
