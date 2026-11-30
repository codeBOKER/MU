import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react"
import {
  useCreateWahaChannel,
  useDeleteWahaChannel,
  useWahaChannelAction,
  useWahaChannelQr,
  useWahaChannelSyncChats,
  useWahaChannels,
} from "@/hooks/useWaha"
import i18n from "@/i18n"
import type { WahaChannel } from "@/types/api"
import { WhatsAppWahaPanel } from "./WhatsAppWahaPanel"

vi.mock("@/hooks/useWaha", () => ({
  useWahaChannels: vi.fn(),
  useCreateWahaChannel: vi.fn(),
  useWahaChannelQr: vi.fn(),
  useWahaChannelSyncChats: vi.fn(),
  useWahaChannelAction: vi.fn(),
  useDeleteWahaChannel: vi.fn(),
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

function channel(overrides: Partial<WahaChannel> = {}): WahaChannel {
  return {
    id: "account-one",
    session_id: "chasqui_one",
    display_name: "Main store",
    status: "SCAN_QR_CODE",
    exists: true,
    me: null,
    phone_number: null,
    last_connected_at: null,
    last_error: null,
    created_at: "2026-11-29T10:00:00Z",
    updated_at: "2026-11-29T10:00:00Z",
    ...overrides,
  }
}

describe("WhatsAppWahaPanel", () => {
  const createMutate = vi.fn()
  const actionMutate = vi.fn()
  const deleteMutate = vi.fn()
  const syncMutate = vi.fn()

  beforeEach(async () => {
    await i18n.changeLanguage("en")
    vi.mocked(useWahaChannels).mockReturnValue({
      data: [],
      isLoading: false,
      isError: false,
      refetch: vi.fn(),
    } as never)
    vi.mocked(useCreateWahaChannel).mockReturnValue(
      mutationMock({ mutate: createMutate })
    )
    vi.mocked(useWahaChannelAction).mockReturnValue(
      mutationMock({ mutate: actionMutate })
    )
    vi.mocked(useDeleteWahaChannel).mockReturnValue(
      mutationMock({ mutate: deleteMutate })
    )
    vi.mocked(useWahaChannelSyncChats).mockReturnValue(
      mutationMock({ mutate: syncMutate })
    )
    vi.mocked(useWahaChannelQr).mockReturnValue({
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

  it("creates a managed account without asking for WAHA credentials", () => {
    render(<WhatsAppWahaPanel />)

    expect(screen.getByText("No WhatsApp accounts yet. Add an account to start pairing.")).toBeTruthy()
    expect(screen.queryByText(/api key/i)).toBeNull()
    fireEvent.change(screen.getByLabelText("Account name"), {
      target: { value: "Main store" },
    })
    fireEvent.click(screen.getByRole("button", { name: "+ Add WhatsApp Account" }))

    expect(createMutate).toHaveBeenCalledWith(
      { display_name: "Main store", request_id: expect.any(String) },
      expect.objectContaining({ onSuccess: expect.any(Function) })
    )
  })

  it("lists independent accounts and displays the selected session QR", () => {
    const primary = channel()
    const secondary = channel({
      id: "account-two",
      session_id: "chasqui_two",
      display_name: "Backup line",
      status: "WORKING",
      phone_number: "51999111222",
      me: { id: "51999111222@c.us", pushName: "Backup line" },
    })
    vi.mocked(useWahaChannels).mockReturnValue({
      data: [primary, secondary],
      isLoading: false,
      isError: false,
      refetch: vi.fn(),
    } as never)
    vi.mocked(useWahaChannelQr).mockReturnValue({
      data: {
        session: "chasqui_one",
        channel_id: primary.id,
        qr_data_uri: "data:image/png;base64,QUJD",
        mimetype: "image/png",
      },
      isLoading: false,
      isFetching: false,
      isError: false,
      refetch: vi.fn(),
    } as never)

    render(<WhatsAppWahaPanel />)

    expect(screen.getByText("+51999111222")).toBeTruthy()
    expect(screen.getByAltText("WhatsApp login QR code").getAttribute("src")).toBe(
      "data:image/png;base64,QUJD"
    )
    fireEvent.click(screen.getByRole("button", { name: /Backup line/ }))
    expect(screen.getByText("WhatsApp is connected")).toBeTruthy()
  })

  it("offers restart, disconnect, and delete actions for a connected account", () => {
    vi.mocked(useWahaChannels).mockReturnValue({
      data: [channel({ status: "WORKING", me: { pushName: "Main store" } })],
      isLoading: false,
      isError: false,
      refetch: vi.fn(),
    } as never)

    render(<WhatsAppWahaPanel />)
    fireEvent.click(screen.getByRole("button", { name: "Restart session" }))
    fireEvent.click(screen.getByRole("button", { name: "Disconnect" }))
    expect(actionMutate).toHaveBeenNthCalledWith(1, {
      channelId: "account-one",
      action: "restart",
    })
    expect(actionMutate).toHaveBeenNthCalledWith(2, {
      channelId: "account-one",
      action: "disconnect",
    })

    fireEvent.click(screen.getByRole("button", { name: "Delete account" }))
    expect(screen.getByText("This logs the account out and removes its WAHA session. Existing conversations remain in Chasqui.")).toBeTruthy()
    fireEvent.click(
      within(screen.getByRole("alertdialog")).getByRole("button", {
        name: "Delete account",
      })
    )
    expect(deleteMutate).toHaveBeenCalledWith("account-one", expect.any(Object))
  })
})
