import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { cleanup, render, screen } from "@testing-library/react"
import { useMediaUrl } from "@/hooks/useMediaUrl"
import i18n from "@/i18n"
import type { MessageItem } from "@/types/api"
import { MessageMedia } from "./MessageMedia"

vi.mock("@/hooks/useMediaUrl", () => ({ useMediaUrl: vi.fn() }))

function makeMessage(overrides: Partial<MessageItem> = {}): MessageItem {
  return {
    id: "msg-1",
    direction: "in",
    type: "audio",
    text: null,
    meta: {},
    created_at: "2026-12-02T12:00:00",
    has_media: false,
    ...overrides,
  }
}

describe("MessageMedia", () => {
  beforeEach(async () => {
    await i18n.changeLanguage("en")
  })

  afterEach(() => {
    cleanup()
    vi.clearAllMocks()
  })

  it("renders a voice-unavailable badge when audio has no stored media", () => {
    vi.mocked(useMediaUrl).mockReturnValue({
      data: undefined,
      isLoading: false,
      isError: false,
    } as never)

    render(<MessageMedia message={makeMessage({ type: "audio", has_media: false })} />)

    expect(screen.getByText("Voice message")).toBeTruthy()
    expect(screen.getByText("Media unavailable")).toBeTruthy()
  })

  it("renders an audio player when stored media loads", () => {
    vi.mocked(useMediaUrl).mockReturnValue({
      data: { url: "http://localhost:9000/hala-media/voice.ogg", expires_in: 300 },
      isLoading: false,
      isError: false,
    } as never)

    const { container } = render(
      <MessageMedia message={makeMessage({ type: "audio", has_media: true })} />
    )

    const audio = container.querySelector("audio")
    expect(audio).toBeTruthy()
    expect(audio?.getAttribute("src")).toBe("http://localhost:9000/hala-media/voice.ogg")
  })

  it("renders nothing for plain text messages", () => {
    vi.mocked(useMediaUrl).mockReturnValue({
      data: undefined,
      isLoading: false,
      isError: false,
    } as never)

    const { container } = render(
      <MessageMedia message={makeMessage({ type: "text", text: "hi", has_media: false })} />
    )

    expect(container.firstChild).toBeNull()
  })
})
