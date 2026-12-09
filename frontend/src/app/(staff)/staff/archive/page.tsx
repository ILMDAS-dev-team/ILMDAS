"use client"

import { ArchiveWorkspace } from "@/components/ArchiveWorkspace"
import { RequireRole } from "@/components/RequireRole"
import { ROLE_DIGITAL_ARCHIVIST, ROLE_LIBRARIAN, ROLE_SYSTEM_ADMINISTRATOR } from "@/lib/roles"

// Librarians may look (ILMDAS-40); only archivists and administrators change files.
const ARCHIVE_VIEW_ROLES = [ROLE_LIBRARIAN, ROLE_DIGITAL_ARCHIVIST, ROLE_SYSTEM_ADMINISTRATOR]

export default function ArchiveStaffPage() {
  return (
    <RequireRole anyRole={ARCHIVE_VIEW_ROLES}>
      <ArchiveWorkspace />
    </RequireRole>
  )
}
