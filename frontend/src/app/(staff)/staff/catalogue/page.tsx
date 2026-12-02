"use client"

import { ResourceRegistry } from "@/components/ResourceRegistry"
import { RequireRole } from "@/components/RequireRole"
import { ROLE_DIGITAL_ARCHIVIST, ROLE_LIBRARIAN, ROLE_SYSTEM_ADMINISTRATOR } from "@/lib/roles"

const CATALOGUE_ROLES = [ROLE_LIBRARIAN, ROLE_DIGITAL_ARCHIVIST, ROLE_SYSTEM_ADMINISTRATOR]

export default function CatalogueStaffPage() {
  return (
    <RequireRole anyRole={CATALOGUE_ROLES}>
      <section>
        <h1>Catalogue</h1>
        <ResourceRegistry />
      </section>
    </RequireRole>
  )
}
