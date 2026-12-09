"use client"

import { LibraryDashboard } from "@/components/LibraryDashboard"
import { RequireRole } from "@/components/RequireRole"

export default function StaffHomePage() {
  return (
    <RequireRole requireStaff>
      <LibraryDashboard />
    </RequireRole>
  )
}
