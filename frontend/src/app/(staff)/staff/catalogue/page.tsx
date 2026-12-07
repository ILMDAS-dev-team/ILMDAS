"use client"

import { useEffect, useState } from "react"
import Link from "next/link"
import { useSearchParams, useRouter } from "next/navigation"
import { RequireRole } from "@/components/RequireRole"
import { CatalogueDashboard } from "@/components/CatalogueDashboard"
import { CatalogueRecordsTable } from "@/components/CatalogueRecordsTable"
import { CatalogueRecordForm } from "@/components/CatalogueRecordForm"
import { CatalogueRecordDetails } from "@/components/CatalogueRecordDetails"
import {
  fetchResource,
  createResource,
  updateResource,
  type BibliographicRecord,
  type RecordInput,
} from "@/lib/catalogue"
import { ROLE_LIBRARIAN, ROLE_DIGITAL_ARCHIVIST, ROLE_SYSTEM_ADMINISTRATOR } from "@/lib/roles"

const CATALOGUE_ROLES = [ROLE_LIBRARIAN, ROLE_DIGITAL_ARCHIVIST, ROLE_SYSTEM_ADMINISTRATOR]

type View = "dashboard" | "records" | "create" | "edit" | "detail"

export default function CatalogueStaffPage() {
  const searchParams = useSearchParams()
  const router = useRouter()
  const [view, setView] = useState<View>("dashboard")
  const [editingRecord, setEditingRecord] = useState<BibliographicRecord | null>(null)
  const [loadingRecord, setLoadingRecord] = useState(false)

  // Initialize view from URL params
  useEffect(() => {
    const viewParam = searchParams.get("view")
    const idParam = searchParams.get("id")

    if (viewParam === "records") setView("records")
    else if (viewParam === "create") setView("create")
    else if (viewParam === "edit" && idParam) {
      setView("edit")
      loadRecordForEdit(parseInt(idParam, 10))
    } else if (viewParam === "detail" && idParam) {
      setView("detail")
    } else {
      setView("dashboard")
    }
  }, [searchParams])

  const loadRecordForEdit = async (id: number) => {
    setLoadingRecord(true)
    try {
      const record = await fetchResource(id)
      setEditingRecord(record)
    } catch {
      setEditingRecord(null)
    } finally {
      setLoadingRecord(false)
    }
  }

  const handleSave = async (input: RecordInput) => {
    if (view === "create") {
      await createResource(input)
    } else if (view === "edit" && editingRecord) {
      await updateResource(editingRecord.id, input)
    }
    router.push("/staff/catalogue?view=records")
    router.refresh()
  }

  const handleCancel = () => {
    router.push("/staff/catalogue?view=records")
  }

  return (
    <RequireRole anyRole={CATALOGUE_ROLES}>
      <div className="catalogue-workspace">
        {view === "dashboard" && <CatalogueDashboard />}
        {view === "records" && <CatalogueRecordsTable />}
        {view === "create" && (
          <div className="catalogue-create-page">
            <header className="catalogue-page-header">
              <nav className="catalogue-breadcrumbs" aria-label="Breadcrumb">
                <Link href="/staff/catalogue?view=dashboard" className="catalogue-breadcrumb">
                  Catalogue
                </Link>
                <span aria-hidden="true">/</span>
                <Link href="/staff/catalogue?view=records" className="catalogue-breadcrumb">
                  Records
                </Link>
                <span aria-hidden="true">/</span>
                <span className="current">Create New Record</span>
              </nav>
              <h1>Create New Catalogue Record</h1>
              <p>
                Enter the bibliographic information for the new catalogue record. Fields marked{" "}
                <span className="catalogue-asterisk">*</span> are required.
              </p>
            </header>
            <CatalogueRecordForm onSave={handleSave} onCancel={handleCancel} />
          </div>
        )}
        {view === "edit" && (
          <div className="catalogue-edit-page">
            <header className="catalogue-page-header">
              <nav className="catalogue-breadcrumbs" aria-label="Breadcrumb">
                <Link href="/staff/catalogue?view=dashboard" className="catalogue-breadcrumb">
                  Catalogue
                </Link>
                <span aria-hidden="true">/</span>
                <Link href="/staff/catalogue?view=records" className="catalogue-breadcrumb">
                  Records
                </Link>
                <span aria-hidden="true">/</span>
                <span className="current">Edit Record</span>
              </nav>
              <h1>{editingRecord ? `Edit: ${editingRecord.title}` : "Edit Catalogue Record"}</h1>
              <p>
                Modify the catalogue record information. Fields marked{" "}
                <span className="catalogue-asterisk">*</span> are required.
              </p>
            </header>
            {loadingRecord ? (
              <div className="catalogue-loading">Loading record...</div>
            ) : editingRecord ? (
              <CatalogueRecordForm
                initialRecord={editingRecord}
                onSave={handleSave}
                onCancel={handleCancel}
              />
            ) : (
              <div className="catalogue-error-state">
                <p>Record not found.</p>
                <button onClick={handleCancel} className="catalogue-btn catalogue-btn-primary">
                  Back to Records
                </button>
              </div>
            )}
          </div>
        )}
        {view === "detail" && (
          <div className="catalogue-detail-page">
            {searchParams.get("id") && (
              <CatalogueRecordDetails recordId={parseInt(searchParams.get("id")!, 10)} />
            )}
          </div>
        )}
      </div>
    </RequireRole>
  )
}
