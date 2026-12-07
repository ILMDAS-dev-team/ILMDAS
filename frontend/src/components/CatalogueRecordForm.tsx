"use client"

import { FormEvent, useCallback, useEffect, useState } from "react"
import { useLanguage } from "@/context/LanguageContext"
import {
  fetchCatalogueMetadata,
  type BibliographicRecord,
  type RecordInput,
  type ResourceType,
  type ResourceStatus,
  DEFAULT_METADATA,
  RESOURCE_TYPES,
  RESOURCE_TYPE_LABELS,
  ACCESS_LEVELS,
  ACCESS_LEVEL_LABELS,
} from "@/lib/catalogue"

type FormErrors = Record<string, string>

const EMPTY_INPUT: RecordInput = {
  title: "",
  subtitle: "",
  author: "",
  additional_contributors: "",
  resource_type: "book",
  edition: "",
  publication_year: "",
  publisher: "",
  place_of_publication: "",
  isbn_issn: "",
  language: "en",
  number_of_pages: "",
  physical_format: "",
  dimensions: "",
  illustrations: "",
  accompanying_materials: "",
  ddc_classification: "",
  ddc_description: "",
  abstract_description: "",
  notes: "",
  keywords: "",
  access_level: "public",
  status: "draft",
}

const REQUIRED_FIELDS: (keyof RecordInput)[] = [
  "title",
  "author",
  "resource_type",
  "publication_year",
  "language",
  "access_level",
  "status",
]

const PARTIAL_YEAR = /^\d{4}$/

function validateInput(input: RecordInput): FormErrors {
  const errors: FormErrors = {}

  if (!input.title.trim()) errors.title = "Title is required."
  if (!input.author.trim()) errors.author = "Author is required."
  if (!input.resource_type) errors.resource_type = "Resource type is required."
  if (!input.publication_year.trim()) {
    errors.publication_year = "Publication year is required."
  } else if (!PARTIAL_YEAR.test(input.publication_year.trim())) {
    errors.publication_year = "Enter a valid year (YYYY)."
  }
  if (!input.language) errors.language = "Language is required."
  if (!input.access_level) errors.access_level = "Access level is required."
  if (!input.status) errors.status = "Status is required."
  if (
    input.isbn_issn &&
    input.isbn_issn.trim() &&
    !/^[\d\-X]+$/.test(input.isbn_issn.trim().replace(/\s/g, ""))
  ) {
    errors.isbn_issn = "Enter a valid ISBN/ISSN (digits and hyphens only)."
  }

  return errors
}

function toInput(record: BibliographicRecord): RecordInput {
  return {
    title: record.title,
    subtitle: record.subtitle ?? "",
    author: record.author,
    additional_contributors: record.additional_contributors ?? "",
    resource_type: record.resource_type,
    edition: record.edition ?? "",
    publication_year: record.publication_year,
    publisher: record.publisher ?? "",
    place_of_publication: record.place_of_publication ?? "",
    isbn_issn: record.isbn_issn ?? "",
    language: record.language,
    number_of_pages: record.number_of_pages ?? "",
    physical_format: record.physical_format ?? "",
    dimensions: record.dimensions ?? "",
    illustrations: record.illustrations ?? "",
    accompanying_materials: record.accompanying_materials ?? "",
    ddc_classification: record.ddc_classification ?? "",
    ddc_description: record.ddc_description ?? "",
    abstract_description: record.abstract_description ?? "",
    notes: record.notes ?? "",
    keywords: record.keywords ?? "",
    access_level: record.access_level,
    status: record.status,
  }
}

export function CatalogueRecordForm({
  initialRecord,
  onSave,
  onCancel,
}: {
  initialRecord?: BibliographicRecord
  onSave: (input: RecordInput) => Promise<void>
  onCancel: () => void
}) {
  const { t } = useLanguage()
  const [metadata, setMetadata] = useState(DEFAULT_METADATA)
  const [input, setInput] = useState<RecordInput>(
    initialRecord ? toInput(initialRecord) : EMPTY_INPUT
  )
  const [errors, setErrors] = useState<FormErrors>({})
  const [saving, setSaving] = useState(false)
  const [generalError, setGeneralError] = useState<string | null>(null)
  const [touched, setTouched] = useState<Set<string>>(new Set())

  useEffect(() => {
    if (initialRecord) {
      setInput(toInput(initialRecord))
    }
    fetchCatalogueMetadata()
      .then(setMetadata)
      .catch(() => setMetadata(DEFAULT_METADATA))
  }, [initialRecord])

  const handleChange = useCallback(
    <K extends keyof RecordInput>(key: K, value: RecordInput[K]) => {
      setInput((prev) => ({ ...prev, [key]: value }))
      setTouched((prev) => new Set([...prev, key]))
      if (errors[key]) {
        setErrors((prev) => {
          const next = { ...prev }
          delete next[key]
          return next
        })
      }
    },
    [errors]
  )

  const handleBlur = useCallback((key: keyof RecordInput) => {
    setTouched((prev) => new Set([...prev, key]))
  }, [])

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setGeneralError(null)

    const validationErrors = validateInput(input)
    setErrors(validationErrors)
    setTouched(new Set(Object.keys(input) as (keyof RecordInput)[]))

    if (Object.keys(validationErrors).length > 0) return

    setSaving(true)
    try {
      await onSave(input)
    } catch (error) {
      setGeneralError(error instanceof Error ? error.message : "Failed to save record.")
    } finally {
      setSaving(false)
    }
  }

  const errorId = (field: string) => `catalogue-${field}-error`
  const inputClass = (field: string) =>
    errors[field] && touched.has(field)
      ? "catalogue-input catalogue-input-error"
      : "catalogue-input"

  const isRequired = (field: keyof RecordInput) => REQUIRED_FIELDS.includes(field)

  return (
    <form className="catalogue-form" onSubmit={handleSubmit} noValidate>
      {generalError && (
        <div className="catalogue-alert catalogue-alert-error" role="alert">
          {generalError}
        </div>
      )}

      <section className="catalogue-card" aria-labelledby="basic-info-heading">
        <h2 id="basic-info-heading">{t("catalogue.form.sections.basicInfo")}</h2>

        <label className="catalogue-field" htmlFor="title">
          <span className="catalogue-label">
            {t("catalogue.form.fields.title")}{" "}
            {isRequired("title") && <span className="catalogue-asterisk">*</span>}
          </span>
          <input
            id="title"
            className={inputClass("title")}
            type="text"
            value={input.title}
            onChange={(e) => handleChange("title", e.target.value)}
            onBlur={() => handleBlur("title")}
            placeholder={t("catalogue.form.placeholders.title")}
            disabled={saving}
            aria-invalid={errors.title && touched.has("title") ? "true" : "false"}
            aria-describedby={errors.title && touched.has("title") ? errorId("title") : undefined}
          />
          <span className="catalogue-help">{t("catalogue.form.help.title")}</span>
          {errors.title && touched.has("title") && (
            <span id={errorId("title")} className="catalogue-error" role="alert">
              ⚠ {errors.title}
            </span>
          )}
        </label>

        <label className="catalogue-field" htmlFor="subtitle">
          <span className="catalogue-label">{t("catalogue.form.fields.subtitle")}</span>
          <input
            id="subtitle"
            className={inputClass("subtitle")}
            type="text"
            value={input.subtitle}
            onChange={(e) => handleChange("subtitle", e.target.value)}
            placeholder={t("catalogue.form.placeholders.subtitle")}
            disabled={saving}
          />
          <span className="catalogue-help">{t("catalogue.form.help.subtitle")}</span>
        </label>

        <div className="catalogue-form-row">
          <label className="catalogue-field" htmlFor="author">
            <span className="catalogue-label">
              {t("catalogue.form.fields.author")}{" "}
              {isRequired("author") && <span className="catalogue-asterisk">*</span>}
            </span>
            <input
              id="author"
              className={inputClass("author")}
              type="text"
              value={input.author}
              onChange={(e) => handleChange("author", e.target.value)}
              onBlur={() => handleBlur("author")}
              placeholder={t("catalogue.form.placeholders.author")}
              disabled={saving}
              aria-invalid={errors.author && touched.has("author") ? "true" : "false"}
              aria-describedby={
                errors.author && touched.has("author") ? errorId("author") : undefined
              }
            />
            <span className="catalogue-help">{t("catalogue.form.help.author")}</span>
            {errors.author && touched.has("author") && (
              <span id={errorId("author")} className="catalogue-error" role="alert">
                ⚠ {errors.author}
              </span>
            )}
          </label>

          <label className="catalogue-field" htmlFor="additional_contributors">
            <span className="catalogue-label">
              {t("catalogue.form.fields.additionalContributors")}
            </span>
            <input
              id="additional_contributors"
              className={inputClass("additional_contributors")}
              type="text"
              value={input.additional_contributors}
              onChange={(e) => handleChange("additional_contributors", e.target.value)}
              placeholder={t("catalogue.form.placeholders.additionalContributors")}
              disabled={saving}
            />
            <span className="catalogue-help">
              {t("catalogue.form.help.additionalContributors")}
            </span>
          </label>
        </div>

        <div className="catalogue-form-row">
          <label className="catalogue-field" htmlFor="resource_type">
            <span className="catalogue-label">
              {t("catalogue.form.fields.resourceType")}{" "}
              {isRequired("resource_type") && <span className="catalogue-asterisk">*</span>}
            </span>
            <select
              id="resource_type"
              className={inputClass("resource_type")}
              value={input.resource_type}
              onChange={(e) => handleChange("resource_type", e.target.value as ResourceType)}
              onBlur={() => handleBlur("resource_type")}
              disabled={saving}
              aria-invalid={errors.resource_type && touched.has("resource_type") ? "true" : "false"}
              aria-describedby={
                errors.resource_type && touched.has("resource_type")
                  ? errorId("resource_type")
                  : undefined
              }
            >
              <option value="">{t("catalogue.form.placeholders.selectResourceType")}</option>
              {RESOURCE_TYPES.map((type) => (
                <option key={type} value={type}>
                  {RESOURCE_TYPE_LABELS[type]}
                </option>
              ))}
            </select>
            {errors.resource_type && touched.has("resource_type") && (
              <span id={errorId("resource_type")} className="catalogue-error" role="alert">
                ⚠ {errors.resource_type}
              </span>
            )}
          </label>

          <label className="catalogue-field" htmlFor="edition">
            <span className="catalogue-label">{t("catalogue.form.fields.edition")}</span>
            <input
              id="edition"
              className={inputClass("edition")}
              type="text"
              value={input.edition}
              onChange={(e) => handleChange("edition", e.target.value)}
              placeholder={t("catalogue.form.placeholders.edition")}
              disabled={saving}
            />
          </label>
        </div>

        <div className="catalogue-form-row">
          <label className="catalogue-field" htmlFor="publication_year">
            <span className="catalogue-label">
              {t("catalogue.form.fields.publicationYear")}{" "}
              {isRequired("publication_year") && <span className="catalogue-asterisk">*</span>}
            </span>
            <input
              id="publication_year"
              className={inputClass("publication_year")}
              type="text"
              value={input.publication_year}
              onChange={(e) => handleChange("publication_year", e.target.value)}
              onBlur={() => handleBlur("publication_year")}
              placeholder="YYYY"
              disabled={saving}
              aria-invalid={
                errors.publication_year && touched.has("publication_year") ? "true" : "false"
              }
              aria-describedby={
                errors.publication_year && touched.has("publication_year")
                  ? errorId("publication_year")
                  : undefined
              }
            />
            <span className="catalogue-help">{t("catalogue.form.help.publicationYear")}</span>
            {errors.publication_year && touched.has("publication_year") && (
              <span id={errorId("publication_year")} className="catalogue-error" role="alert">
                ⚠ {errors.publication_year}
              </span>
            )}
          </label>

          <label className="catalogue-field" htmlFor="language">
            <span className="catalogue-label">
              {t("catalogue.form.fields.language")}{" "}
              {isRequired("language") && <span className="catalogue-asterisk">*</span>}
            </span>
            <select
              id="language"
              className={inputClass("language")}
              value={input.language}
              onChange={(e) => handleChange("language", e.target.value)}
              onBlur={() => handleBlur("language")}
              disabled={saving}
              aria-invalid={errors.language && touched.has("language") ? "true" : "false"}
              aria-describedby={
                errors.language && touched.has("language") ? errorId("language") : undefined
              }
            >
              <option value="">{t("catalogue.form.placeholders.selectLanguage")}</option>
              {metadata.languages.map((lang) => (
                <option key={lang.value} value={lang.value}>
                  {lang.label}
                </option>
              ))}
            </select>
            {errors.language && touched.has("language") && (
              <span id={errorId("language")} className="catalogue-error" role="alert">
                ⚠ {errors.language}
              </span>
            )}
          </label>
        </div>

        <div className="catalogue-form-row">
          <label className="catalogue-field" htmlFor="publisher">
            <span className="catalogue-label">{t("catalogue.form.fields.publisher")}</span>
            <input
              id="publisher"
              className={inputClass("publisher")}
              type="text"
              value={input.publisher}
              onChange={(e) => handleChange("publisher", e.target.value)}
              placeholder={t("catalogue.form.placeholders.publisher")}
              disabled={saving}
            />
          </label>

          <label className="catalogue-field" htmlFor="place_of_publication">
            <span className="catalogue-label">{t("catalogue.form.fields.placeOfPublication")}</span>
            <input
              id="place_of_publication"
              className={inputClass("place_of_publication")}
              type="text"
              value={input.place_of_publication}
              onChange={(e) => handleChange("place_of_publication", e.target.value)}
              placeholder={t("catalogue.form.placeholders.placeOfPublication")}
              disabled={saving}
            />
          </label>
        </div>

        <label className="catalogue-field" htmlFor="isbn_issn">
          <span className="catalogue-label">{t("catalogue.form.fields.isbnIssn")}</span>
          <input
            id="isbn_issn"
            className={inputClass("isbn_issn")}
            type="text"
            value={input.isbn_issn}
            onChange={(e) => handleChange("isbn_issn", e.target.value)}
            onBlur={() => handleBlur("isbn_issn")}
            placeholder={t("catalogue.form.placeholders.isbnIssn")}
            disabled={saving}
            aria-invalid={errors.isbn_issn && touched.has("isbn_issn") ? "true" : "false"}
            aria-describedby={
              errors.isbn_issn && touched.has("isbn_issn") ? errorId("isbn_issn") : undefined
            }
          />
          <span className="catalogue-help">{t("catalogue.form.help.isbnIssn")}</span>
          {errors.isbn_issn && touched.has("isbn_issn") && (
            <span id={errorId("isbn_issn")} className="catalogue-error" role="alert">
              ⚠ {errors.isbn_issn}
            </span>
          )}
        </label>
      </section>

      <section className="catalogue-card" aria-labelledby="physical-heading">
        <h2 id="physical-heading">{t("catalogue.form.sections.physicalDescription")}</h2>

        <div className="catalogue-form-row">
          <label className="catalogue-field" htmlFor="number_of_pages">
            <span className="catalogue-label">{t("catalogue.form.fields.numberOfPages")}</span>
            <input
              id="number_of_pages"
              className={inputClass("number_of_pages")}
              type="text"
              value={input.number_of_pages}
              onChange={(e) => handleChange("number_of_pages", e.target.value)}
              placeholder={t("catalogue.form.placeholders.numberOfPages")}
              disabled={saving}
            />
          </label>

          <label className="catalogue-field" htmlFor="physical_format">
            <span className="catalogue-label">{t("catalogue.form.fields.physicalFormat")}</span>
            <input
              id="physical_format"
              className={inputClass("physical_format")}
              type="text"
              value={input.physical_format}
              onChange={(e) => handleChange("physical_format", e.target.value)}
              placeholder={t("catalogue.form.placeholders.physicalFormat")}
              disabled={saving}
            />
          </label>
        </div>

        <div className="catalogue-form-row">
          <label className="catalogue-field" htmlFor="dimensions">
            <span className="catalogue-label">{t("catalogue.form.fields.dimensions")}</span>
            <input
              id="dimensions"
              className={inputClass("dimensions")}
              type="text"
              value={input.dimensions}
              onChange={(e) => handleChange("dimensions", e.target.value)}
              placeholder={t("catalogue.form.placeholders.dimensions")}
              disabled={saving}
            />
          </label>

          <label className="catalogue-field" htmlFor="illustrations">
            <span className="catalogue-label">{t("catalogue.form.fields.illustrations")}</span>
            <input
              id="illustrations"
              className={inputClass("illustrations")}
              type="text"
              value={input.illustrations}
              onChange={(e) => handleChange("illustrations", e.target.value)}
              placeholder={t("catalogue.form.placeholders.illustrations")}
              disabled={saving}
            />
          </label>
        </div>

        <label className="catalogue-field" htmlFor="accompanying_materials">
          <span className="catalogue-label">
            {t("catalogue.form.fields.accompanyingMaterials")}
          </span>
          <textarea
            id="accompanying_materials"
            className={inputClass("accompanying_materials")}
            value={input.accompanying_materials}
            onChange={(e) => handleChange("accompanying_materials", e.target.value)}
            placeholder={t("catalogue.form.placeholders.accompanyingMaterials")}
            disabled={saving}
            rows={2}
          />
        </label>
      </section>

      <section className="catalogue-card" aria-labelledby="classification-heading">
        <h2 id="classification-heading">{t("catalogue.form.sections.classification")}</h2>

        <div className="catalogue-form-row">
          <label className="catalogue-field" htmlFor="ddc_classification">
            <span className="catalogue-label">{t("catalogue.form.fields.ddcClassification")}</span>
            <input
              id="ddc_classification"
              className={inputClass("ddc_classification")}
              type="text"
              value={input.ddc_classification}
              onChange={(e) => handleChange("ddc_classification", e.target.value)}
              placeholder={t("catalogue.form.placeholders.ddcClassification")}
              disabled={saving}
            />
            <span className="catalogue-help">{t("catalogue.form.help.ddcClassification")}</span>
          </label>

          <label className="catalogue-field" htmlFor="ddc_description">
            <span className="catalogue-label">{t("catalogue.form.fields.ddcDescription")}</span>
            <input
              id="ddc_description"
              className={inputClass("ddc_description")}
              type="text"
              value={input.ddc_description}
              onChange={(e) => handleChange("ddc_description", e.target.value)}
              placeholder={t("catalogue.form.placeholders.ddcDescription")}
              disabled={saving}
            />
          </label>
        </div>
      </section>

      <section className="catalogue-card" aria-labelledby="additional-heading">
        <h2 id="additional-heading">{t("catalogue.form.sections.additionalInfo")}</h2>

        <label className="catalogue-field" htmlFor="abstract_description">
          <span className="catalogue-label">{t("catalogue.form.fields.abstractDescription")}</span>
          <textarea
            id="abstract_description"
            className={inputClass("abstract_description")}
            value={input.abstract_description}
            onChange={(e) => handleChange("abstract_description", e.target.value)}
            placeholder={t("catalogue.form.placeholders.abstractDescription")}
            disabled={saving}
            rows={4}
          />
          <span className="catalogue-help">{t("catalogue.form.help.abstractDescription")}</span>
        </label>

        <label className="catalogue-field" htmlFor="notes">
          <span className="catalogue-label">{t("catalogue.form.fields.notes")}</span>
          <textarea
            id="notes"
            className={inputClass("notes")}
            value={input.notes}
            onChange={(e) => handleChange("notes", e.target.value)}
            placeholder={t("catalogue.form.placeholders.notes")}
            disabled={saving}
            rows={3}
          />
        </label>

        <label className="catalogue-field" htmlFor="keywords">
          <span className="catalogue-label">{t("catalogue.form.fields.keywords")}</span>
          <input
            id="keywords"
            className={inputClass("keywords")}
            type="text"
            value={input.keywords}
            onChange={(e) => handleChange("keywords", e.target.value)}
            placeholder={t("catalogue.form.placeholders.keywords")}
            disabled={saving}
          />
          <span className="catalogue-help">{t("catalogue.form.help.keywords")}</span>
        </label>
      </section>

      <section className="catalogue-card" aria-labelledby="management-heading">
        <h2 id="management-heading">{t("catalogue.form.sections.recordManagement")}</h2>

        <div className="catalogue-form-row">
          <label className="catalogue-field" htmlFor="access_level">
            <span className="catalogue-label">
              {t("catalogue.form.fields.accessLevel")}{" "}
              {isRequired("access_level") && <span className="catalogue-asterisk">*</span>}
            </span>
            <div
              className="catalogue-toggles"
              role="group"
              aria-label={t("catalogue.form.fields.accessLevel")}
            >
              {ACCESS_LEVELS.map((level) => (
                <button
                  key={level}
                  type="button"
                  className={`catalogue-toggle ${input.access_level === level ? "active" : ""}`}
                  aria-pressed={input.access_level === level}
                  onClick={() => handleChange("access_level", level)}
                  disabled={saving}
                >
                  {ACCESS_LEVEL_LABELS[level]}
                </button>
              ))}
            </div>
            {errors.access_level && touched.has("access_level") && (
              <span className="catalogue-error" role="alert">
                ⚠ {errors.access_level}
              </span>
            )}
          </label>

          <label className="catalogue-field" htmlFor="status">
            <span className="catalogue-label">
              {t("catalogue.form.fields.status")}{" "}
              {isRequired("status") && <span className="catalogue-asterisk">*</span>}
            </span>
            <select
              id="status"
              className={inputClass("status")}
              value={input.status}
              onChange={(e) => handleChange("status", e.target.value as ResourceStatus)}
              onBlur={() => handleBlur("status")}
              disabled={saving}
              aria-invalid={errors.status && touched.has("status") ? "true" : "false"}
              aria-describedby={
                errors.status && touched.has("status") ? errorId("status") : undefined
              }
            >
              <option value="draft">{t("catalogue.status.draft")}</option>
              <option value="published">{t("catalogue.status.published")}</option>
              <option value="archived">{t("catalogue.status.archived")}</option>
            </select>
            {errors.status && touched.has("status") && (
              <span id={errorId("status")} className="catalogue-error" role="alert">
                ⚠ {errors.status}
              </span>
            )}
          </label>
        </div>
      </section>

      <div className="catalogue-form-actions">
        <button
          type="button"
          className="catalogue-btn catalogue-btn-outline"
          onClick={onCancel}
          disabled={saving}
        >
          {t("catalogue.form.actions.cancel")}
        </button>
        <button
          type="submit"
          className="catalogue-btn catalogue-btn-primary"
          disabled={saving}
          aria-busy={saving}
        >
          {saving ? t("catalogue.form.actions.saving") : t("catalogue.form.actions.save")}
        </button>
      </div>
    </form>
  )
}
