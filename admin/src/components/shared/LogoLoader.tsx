import { HalaMark } from "@/components/brand/HalaMark"
import { cn } from "@/lib/utils"

interface LogoLoaderProps {
  label: string
  size?: "compact" | "large"
  className?: string
}

export function LogoLoader({ label, size = "compact", className }: LogoLoaderProps) {
  const large = size === "large"

  return (
    <div
      role="status"
      aria-label={label}
      className={cn(
        "flex text-muted-foreground",
        large
          ? "flex-col items-center gap-3 text-sm"
          : "inline-flex items-center gap-2 text-xs",
        className
      )}
    >
      <HalaMark
        animated
        variant="loading"
        className={large ? "size-20" : "size-6"}
      />
      <span>{label}</span>
    </div>
  )
}
