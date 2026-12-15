"use client"

import { RequireRole } from "@/components/RequireRole"
import { StaffCirculationWorkspace } from "@/components/StaffCirculationWorkspace"
import { ROLE_LIBRARIAN, ROLE_MANAGER, ROLE_SYSTEM_ADMINISTRATOR } from "@/lib/roles"

const CIRCULATION_ROLES = [ROLE_LIBRARIAN, ROLE_MANAGER, ROLE_SYSTEM_ADMINISTRATOR]

export default function StaffCirculationPage() {
  return (
    <RequireRole anyRole={CIRCULATION_ROLES}>
      <StaffCirculationWorkspace />
    </RequireRole>
  )
}
