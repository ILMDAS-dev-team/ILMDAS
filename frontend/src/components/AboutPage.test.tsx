import { render, screen } from "@testing-library/react"
import { AboutPage } from "@/components/AboutPage"

describe("AboutPage", () => {
  test("introduces IQQO with the required heading and lead paragraph", () => {
    render(<AboutPage />)

    expect(
      screen.getByRole("heading", {
        level: 1,
        name: "Oromia Research and Study Institute (IQQO)",
      })
    ).toBeInTheDocument()
    expect(screen.getByText(/IQQO is an independent research institute/)).toBeInTheDocument()
  })

  test("renders every institutional section with the supplied copy", () => {
    render(<AboutPage />)

    for (const heading of [
      "Who we are",
      "Vision and mission",
      "Core values",
      "What IQQO does",
      "About ILMDAS",
      "Who ILMDAS is for",
      "Contact and background",
    ]) {
      expect(screen.getByRole("heading", { level: 2, name: heading })).toBeInTheDocument()
    }

    expect(screen.getByText("Vision.")).toBeInTheDocument()
    expect(screen.getByText(/To raise the Oromo nation/)).toBeInTheDocument()
    expect(screen.getByText("Mission.")).toBeInTheDocument()
    expect(screen.getByText(/To conduct scientific research/)).toBeInTheDocument()
  })

  test("shows the core values in English, Afaan Oromoo and Amharic", () => {
    render(<AboutPage />)

    const values = [
      ["People-centred commitment", "Aantummaa Ummataa", "የሕዝብ ወገንተኝነት"],
      ["Respect for culture", "Kabaja Aadaa", "ባህልን ማክበር"],
      ["Professionalism", "Gahumsa Ogummaa", "የሙያ ብቃት"],
      ["Inclusive participation", "Hirmaachisummaa", "አሳታፊነት"],
      ["Teamwork", "Gareen Hojjechuu", "በቡድን መስራት"],
      ["Research ethics", "Naamusa Ogummaa", "የሙያ ስነምግባር"],
    ]

    for (const [english, oromo, amharic] of values) {
      expect(screen.getByRole("heading", { level: 3, name: english })).toBeInTheDocument()
      expect(screen.getByText(oromo)).toHaveAttribute("lang", "om")
      expect(screen.getByText(amharic)).toHaveAttribute("lang", "am")
    }
  })

  test("lists the ILMDAS audiences and separates the background details", () => {
    const { container } = render(<AboutPage />)

    expect(screen.getByRole("list")).toBeInTheDocument()
    expect(screen.getAllByRole("listitem")).toHaveLength(4)
    expect(screen.getByText(/Researchers and students/)).toBeInTheDocument()
    expect(screen.getByText(/Library and archive staff/)).toBeInTheDocument()

    expect(screen.getByRole("heading", { level: 3, name: "Established" })).toBeInTheDocument()
    expect(screen.getByRole("heading", { level: 3, name: "Legal basis" })).toBeInTheDocument()
    expect(screen.getByRole("heading", { level: 3, name: "Core mandate" })).toBeInTheDocument()
    expect(screen.getByText(/Proclamation No. 242\/2021/)).toBeInTheDocument()
    expect(container.querySelectorAll("hr")).toHaveLength(7)
  })

  test("keeps a valid heading hierarchy without skipping heading levels", () => {
    const { container } = render(<AboutPage />)

    expect(container.querySelectorAll("h1")).toHaveLength(1)
    expect(container.querySelectorAll("h4, h5, h6")).toHaveLength(0)
    expect(container.querySelectorAll("h3").length).toBeGreaterThan(0)
  })
})
