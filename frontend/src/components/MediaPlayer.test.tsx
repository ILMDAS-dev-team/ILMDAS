import { fireEvent, render, screen, within } from "@testing-library/react"
import { AccessPanel } from "@/components/AccessPanel"
import { MediaPlayer } from "@/components/MediaPlayer"
import { LanguageProvider } from "@/context/LanguageContext"
import type { CatalogueItemDetail, ItemCopy, ItemMedia } from "@/lib/publicCatalogue"

beforeEach(() => {
  document.cookie = "ilmdas_lang=; path=/; max-age=0"
})

function media(overrides: Partial<ItemMedia> = {}): ItemMedia {
  return {
    id: 41,
    kind: "video",
    label: "",
    mime: "video/mp4",
    size: 1000,
    duration_seconds: 95,
    pages: null,
    rights_statement: "CC BY 4.0",
    attribution: "Wikimedia Commons",
    source_url: "https://commons.wikimedia.org/",
    can_open: true,
    ...overrides,
  }
}

function item(overrides: Partial<CatalogueItemDetail> = {}): CatalogueItemDetail {
  return {
    id: 20,
    identifier: "DEMO-0020",
    title: "Coffee ceremony",
    creator: "IQQO",
    resource_type: "video",
    format: "video",
    publication_date: "2024",
    publication_year: "2024",
    language: "om",
    category: "culture",
    access_level: "public",
    published_at: null,
    has_file: true,
    has_cover: false,
    description: "",
    access: {
      can_read: true,
      reason: "public",
      access_level: "public",
      category: "culture",
      unlocking_plans: [],
    },
    media: [media()],
    copies: [],
    ...overrides,
  } as CatalogueItemDetail
}

function renderWith(node: React.ReactNode) {
  return render(<LanguageProvider>{node}</LanguageProvider>)
}

// ---- Player ----

test("a video streams from the media endpoint with full screen and speed", () => {
  const video = item()
  const requestFullscreen = jest.fn().mockResolvedValue(undefined)
  HTMLElement.prototype.requestFullscreen = requestFullscreen
  renderWith(<MediaPlayer item={video} media={video.media} />)

  const player = screen.getByRole("region", { name: "Coffee ceremony: video" })
  expect(player).toHaveAttribute("id", "player")
  const element = player.querySelector("video")
  expect(element?.getAttribute("src")).toMatch(/\/api\/v1\/catalogue\/items\/20\/media\/41\/$/)
  expect(element).toHaveAttribute("controlsList", "nodownload")
  expect(screen.getByText("1:35")).toBeInTheDocument()

  fireEvent.change(screen.getByLabelText("Speed"), { target: { value: "1.5" } })
  expect((element as HTMLVideoElement).playbackRate).toBe(1.5)
  fireEvent.click(screen.getByRole("button", { name: "Full screen" }))
  expect(requestFullscreen).toHaveBeenCalled()
})

test("several parts get a picker that switches the file", () => {
  const parts = [media(), media({ id: 42, label: "Part two", duration_seconds: 3725 })]
  const show = item({ media: parts })
  renderWith(<MediaPlayer item={show} media={parts} />)
  const picker = screen.getByLabelText("Part")
  expect(within(picker).getByRole("option", { name: "Part two · 1:02:05" })).toBeInTheDocument()
  fireEvent.change(picker, { target: { value: "1" } })
  expect(document.querySelector("video")?.getAttribute("src")).toMatch(/\/media\/42\/$/)
})

test("audio plays in an audio element beside the cover art", () => {
  const song = item({ resource_type: "audio", format: "audio" })
  const track = [media({ kind: "audio", mime: "audio/mpeg" })]
  renderWith(<MediaPlayer item={song} media={track} />)
  expect(document.querySelector("audio")).toHaveAttribute("aria-label", "Coffee ceremony: audio")
  expect(document.querySelector("video")).toBeNull()
})

test("a reader who may not play it sees why and how to get access, never the file", () => {
  const locked = item({
    access_level: "member",
    access: {
      can_read: false,
      reason: "sign_in",
      access_level: "member",
      category: "culture",
      unlocking_plans: [],
    },
    media: [media({ can_open: false })],
  })
  renderWith(<MediaPlayer item={locked} media={locked.media} />)
  expect(screen.getByText("This recording is for members")).toBeInTheDocument()
  expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute(
    "href",
    "/login?next=%2Fcatalogue%2F20"
  )
  expect(document.querySelector("video")).toBeNull()
  expect(screen.queryByLabelText("Speed")).toBeNull()
})

// ---- Availability card ----

test("the card offers Watch, which jumps to the player", () => {
  renderWith(<AccessPanel item={item()} />)
  expect(screen.getByText("Open access")).toBeInTheDocument()
  expect(screen.getByRole("link", { name: "Watch" })).toHaveAttribute("href", "#player")
  expect(screen.getByText("Digital copy: available")).toBeInTheDocument()
})

test("a printed book shows its shelf copy and is available at the library", () => {
  const copy: ItemCopy = {
    call_number: "823.914 ACH",
    location: "Main reading room · Shelf B-03",
    status: "available",
    status_label: "Available",
    loanable: true,
  }
  const book = item({
    resource_type: "book",
    format: "books",
    has_file: false,
    media: [],
    copies: [copy],
  })
  renderWith(<AccessPanel item={book} />)
  expect(screen.getByText("Available at main library")).toBeInTheDocument()
  expect(screen.getByText("823.914 ACH")).toBeInTheDocument()
  expect(screen.getByText("Main reading room · Shelf B-03")).toBeInTheDocument()
  expect(screen.getByText("Digital copy: not yet digitised")).toBeInTheDocument()
  // Borrowing isn't built yet.
  expect(screen.queryByRole("button", { name: /Reserve|Add to list/ })).toBeNull()
})
