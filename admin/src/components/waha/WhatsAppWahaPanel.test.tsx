import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { cleanup, fireEvent, render, screen } from "@testing-library/react"
import { MemoryRouter } from "react-router-dom"
import {
  useWahaLogout,
  useWahaQr,
  useWahaRestart,
  useWahaStart,
  useWahaStatus,
  useWahaSyncChats,
} from "@/hooks/useWaha"
import i18n from "@/i18n"
import { WhatsAppWahaPanel } from "./WhatsAppWahaPanel"

vi.mock("@/hooks/useWaha", () => ({
  useWahaStatus: vi.fn(),
  useWahaQr: vi.fn(),
  useWahaStart: vi.fn(),
  useWahaRestart: vi.fn(),
  useWahaLogout: vi.fn(),
  useWahaSyncChats: vi.fn(),
}))

function mutationMock(overrides: Record<string, unknown> = {}) {
  return {
    mutate: vi.fn(),
    isPending: false,
    isError: false,
    data: undefined,
    ...overrides,
  } as never
}

describe("WhatsAppWahaPanel", () => {
  const startMutate = vi.fn()
  const restartMutate = vi.fn()
  const logoutMutate = vi.fn()
  const syncMutate = vi.fn()

  beforeEach(async () => {
    await i18n.changeLanguage("en")
    vi.mocked(useWahaStart).mockReturnValue(mutationMock({ mutate: startMutate }))
    vi.mocked(useWahaRestart).mockReturnValue(mutationMock({ mutate: restartMutate }))
    vi.mocked(useWahaLogout).mockReturnValue(mutationMock({ mutate: logoutMutate }))
    vi.mocked(useWahaSyncChats).mockReturnValue(mutationMock({ mutate: syncMutate }))
    vi.mocked(useWahaQr).mockReturnValue({
      data: undefined,
      isLoading: false,
      isFetching: false,
      isError: false,
      refetch: vi.fn(),
    } as never)
  })

  afterEach(async () => {
    cleanup()
    vi.clearAllMocks()
    await i18n.changeLanguage("en")
  })

  it("allows starting WhatsApp session when stopped without asking for any API key", () => {
    vi.mocked(useWahaStatus).mockReturnValue({
      data: {
        configured: true,
        reachable: true,
        session: "default",
        status: "STOPPED",
        exists: false,
        me: null,
        error: null,
      },
      isLoading: false,
      refetch: vi.fn(),
    } as never)

    render(
      <MemoryRouter>
        <WhatsAppWahaPanel />
      </MemoryRouter>
    )

    expect(screen.getByText("Disconnected")).toBeTruthy()
    expect(screen.queryByText(/api key/i)).toBeNull()

    fireEvent.click(screen.getByRole("button", { name: "Connect WhatsApp" }))
    expect(startMutate).toHaveBeenCalledOnce()
  })

  it("displays the QR code inside Admin UI when status is SCAN_QR_CODE", () => {
    vi.mocked(useWahaStatus).mockReturnValue({
      data: {
        configured: true,
        reachable: true,
        session: "default",
        status: "SCAN_QR_CODE",
        exists: true,
        me: null,
        error: null,
      },
      isLoading: false,
      refetch: vi.fn(),
    } as never)
    vi.mocked(useWahaQr).mockReturnValue({
      data: {
        session: "default",
        qr_data_uri: "data:image/png;base64,QUJD",
        mimetype: "image/png",
      },
      isLoading: false,
      isFetching: false,
      isError: false,
      refetch: vi.fn(),
    } as never)

    render(
      <MemoryRouter>
        <WhatsAppWahaPanel />
      </MemoryRouter>
    )

    const img = screen.getByAltText("WhatsApp login QR code") as HTMLImageElement
    expect(img.getAttribute("src")).toBe("data:image/png;base64,QUJD")
    expect(screen.getByText("Scan this QR code with WhatsApp")).toBeTruthy()
  })

  it("automatically syncs and renders at least 10 recent chats after login", () => {
    const sampleChats = Array.from({ length: 10 }, (_, idx) => ({
      contact_id: `contact-${idx + 1}`,
      external_id: `5199900000${idx}@c.us`,
      wa_id: `5199900000${idx}`,
      display_name: `Chat User ${idx + 1}`,
      message_count: 2,
      new_messages: 2,
      last_message: {
        direction: "in",
        type: "text",
        text: `Recent message ${idx + 1}`,
        created_at: "2026-11-27T12:00:00Z",
      },
    }))

    vi.mocked(useWahaStatus).mockReturnValue({
      data: {
        configured: true,
        reachable: true,
        session: "default",
        status: "SCAN_QR_CODE",
        exists: true,
        me: null,
        error: null,
      },
      isLoading: false,
      refetch: vi.fn(),
    } as never)

    const { rerender } = render(
      <MemoryRouter>
        <WhatsAppWahaPanel />
      </MemoryRouter>
    )
    expect(syncMutate).not.toHaveBeenCalled()

    vi.mocked(useWahaStatus).mockReturnValue({
      data: {
        configured: true,
        reachable: true,
        session: "default",
        status: "WORKING",
        exists: true,
        me: { id: "51999111222@c.us", pushName: "Shop Owner" },
        error: null,
      },
      isLoading: false,
      refetch: vi.fn(),
    } as never)
    vi.mocked(useWahaSyncChats).mockReturnValue(
      mutationMock({
        mutate: syncMutate,
        data: {
          fetched_chats: 10,
          synced_messages: 20,
          chats: sampleChats,
        },
      })
    )

    rerender(
      <MemoryRouter>
        <WhatsAppWahaPanel />
      </MemoryRouter>
    )

    expect(syncMutate).toHaveBeenCalledWith(20)
    expect(screen.getByText("Signed in as Shop Owner")).toBeTruthy()
    for (let i = 1; i <= 10; i++) {
      expect(screen.getByText(`Chat User ${i}`)).toBeTruthy()
    }
  })
})
