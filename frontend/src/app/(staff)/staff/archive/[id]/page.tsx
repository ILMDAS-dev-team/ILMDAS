"use client"

import { use } from "react"
import { ArchiveReview } from "@/components/ArchiveReview"
import { RequireRole } from "@/components/RequireRole"
import { ROLE_DIGITAL_ARCHIVIST, ROLE_LIBRARIAN, ROLE_SYSTEM_ADMINISTRATOR } from "@/lib/roles"

const ARCHIVE_VIEW_ROLES = [ROLE_LIBRARIAN, ROLE_DIGITAL_ARCHIVIST, ROLE_SYSTEM_ADMINISTRATOR]

export default function ArchiveObjectPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params)
  return (
    <RequireRole anyRole={ARCHIVE_VIEW_ROLES}>
      <ArchiveReview id={Number(id)} />
    </RequireRole>
  )
}
