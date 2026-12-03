import type { CSSProperties } from "react"
import { cn } from "@/lib/utils"

type HalaMarkVariant = "regular" | "maximized" | "loading"

interface HalaMarkProps {
  className?: string
  animated?: boolean
  variant?: HalaMarkVariant
  label?: string
}

const rays = [
  { index: 0, kind: "bar", line: [200, 70, 200, 142], offset: [0, -12] },
  { index: 1, kind: "loop", rotation: 45, offset: [8.5, -8.5] },
  { index: 2, kind: "bar", line: [258, 200, 330, 200], offset: [12, 0] },
  { index: 3, kind: "loop", rotation: 135, offset: [8.5, 8.5] },
  { index: 4, kind: "bar", line: [200, 258, 200, 330], offset: [0, 12] },
  { index: 5, kind: "loop", rotation: 225, offset: [-8.5, 8.5] },
  { index: 6, kind: "bar", line: [70, 200, 142, 200], offset: [-12, 0] },
  { index: 7, kind: "loop", rotation: 315, offset: [-8.5, -8.5] },
] as const

const loopPath = "M -22 -136 L -22 -72 A 22 22 0 0 0 22 -72 L 22 -136"

function rayStyle(index: number): CSSProperties {
  return {
    "--idx": index,
    "--delay": `${index * -0.15}s`,
  } as CSSProperties
}

export function HalaMark({
  className,
  animated = false,
  variant = "regular",
  label,
}: HalaMarkProps) {
  const maximized = variant === "maximized"
  const strokeWidth = maximized ? 32 : variant === "loading" ? 30 : 30

  return (
    <svg
      viewBox="0 0 400 400"
      className={cn(
        "shrink-0 text-primary",
        animated && "hala-logo-burst",
        className
      )}
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      fill="none"
      stroke="currentColor"
      strokeWidth={strokeWidth}
      strokeLinecap="round"
      strokeLinejoin="round"
      focusable="false"
    >
      {rays.map((ray) => (
        <g
          key={ray.index}
          className="burst-el"
          style={rayStyle(ray.index)}
        >
          <g transform={`translate(${ray.offset[0]} ${ray.offset[1]})`}>
            {ray.kind === "bar" ? (
              <line
                x1={
                  maximized && ray.index === 2
                    ? 272
                    : maximized && ray.index === 6
                      ? 64
                      : ray.line[0]
                }
                y1={
                  maximized && ray.index === 0
                    ? 64
                    : maximized && ray.index === 4
                      ? 272
                      : ray.line[1]
                }
                x2={
                  maximized && ray.index === 2
                    ? 336
                    : maximized && ray.index === 6
                      ? 128
                      : ray.line[2]
                }
                y2={
                  maximized && ray.index === 0
                    ? 128
                    : maximized && ray.index === 4
                      ? 336
                      : ray.line[3]
                }
              />
            ) : (
              <g transform={`translate(200 200) rotate(${ray.rotation})`}>
                <path d={loopPath} />
              </g>
            )}
          </g>
        </g>
      ))}
    </svg>
  )
}
