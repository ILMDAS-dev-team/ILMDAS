import type { Metadata } from "next"
import { AboutPage } from "@/components/AboutPage"

export const metadata: Metadata = {
  title: "About IQQO | ILMDAS",
  description:
    "Learn about the Oromia Research and Study Institute (IQQO), its vision, mission and core values, and the ILMDAS library and digital archive system.",
}

export default function AboutRoute() {
  return <AboutPage />
}
