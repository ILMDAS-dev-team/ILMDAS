"use client"

import type { FieldErrors } from "@/lib/apiErrors"
import {
  EBOOK_FILE_FORMATS,
  WCAG_LEVELS,
  type CatalogueMetadata,
  type EbookCreatorDraft,
  type EbookDraft,
  type Resource,
} from "@/lib/catalogue"

function inputClass(field: string, errors: FieldErrors): string {
  return errors[field] ? "catalogue-input catalogue-input-error" : "catalogue-input"
}

function FieldError({ field, errors }: { field: string; errors: FieldErrors }) {
  if (!errors[field]) return null
  return (
    <span id={`catalogue-${field}-error`} className="catalogue-error" role="alert">
      ⚠ {errors[field]}
    </span>
  )
}

function TriStateSelect({
  id,
  field,
  label,
  value,
  onChange,
  disabled,
  errors,
}: {
  id: string
  field: string
  label: string
  value: string
  onChange: (value: string) => void
  disabled: boolean
  errors: FieldErrors
}) {
  return (
    <label className="catalogue-field" htmlFor={id}>
      <span className="catalogue-label">{label}</span>
      <select
        id={id}
        className={inputClass(field, errors)}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        disabled={disabled}
        aria-invalid={errors[field] ? true : undefined}
        aria-describedby={errors[field] ? `catalogue-${field}-error` : undefined}
      >
        <option value="">Not specified</option>
        <option value="true">Yes</option>
        <option value="false">No</option>
      </select>
      <FieldError field={field} errors={errors} />
    </label>
  )
}

type Props = {
  ebook: EbookDraft
  metadata: CatalogueMetadata
  errors: FieldErrors
  busy: boolean
  editingResource: Resource | null
  requireCreator: boolean
  onChange: <K extends keyof EbookDraft>(key: K, value: EbookDraft[K]) => void
  onCreatorsChange: (creators: EbookCreatorDraft[]) => void
}

/**
 * First-version e-book metadata fields (required at registration, optional later and
 * read-only system values). Driven by the configured option lists where provided.
 */
export function EbookMetadataFields({
  ebook,
  metadata,
  errors,
  busy,
  editingResource,
  requireCreator,
  onChange,
  onCreatorsChange,
}: Props) {
  const carrierOptions = metadata.carriers ?? [
    { value: "text", label: "Text" },
    { value: "computer", label: "Computer" },
    { value: "online_resource", label: "Online resource" },
  ]
  const acquisitionOptions = metadata.acquisition_models ?? []
  const roleOptions = metadata.creator_roles ?? [
    { value: "author", label: "Author" },
    { value: "editor", label: "Editor" },
    { value: "translator", label: "Translator" },
  ]
  const fileFormatOptions = metadata.file_formats ?? EBOOK_FILE_FORMATS
  const wcagOptions = metadata.wcag_levels ?? WCAG_LEVELS
  const creatorError = errors.creators ?? errors.creator

  function updateCreator(index: number, patch: Partial<EbookCreatorDraft>) {
    onCreatorsChange(ebook.creators.map((row, i) => (i === index ? { ...row, ...patch } : row)))
  }

  function addCreator() {
    onCreatorsChange([
      ...ebook.creators,
      { name: "", role: "author", affiliation: "", authority_record: "" },
    ])
  }

  function removeCreator(index: number) {
    onCreatorsChange(ebook.creators.filter((_, i) => i !== index))
  }

  return (
    <>
      <section
        className="catalogue-card"
        aria-labelledby="ebook-registration-heading"
        data-testid="ebook-fields"
      >
        <h2 id="ebook-registration-heading">E-book registration metadata</h2>
        <p className="catalogue-help">
          Required when an e-book is first registered; subtitle is used when the title has one.
        </p>

        <label className="catalogue-field" htmlFor="ebook-subtitle">
          <span className="catalogue-label">Subtitle (if present)</span>
          <input
            id="ebook-subtitle"
            className={inputClass("subtitle", errors)}
            type="text"
            value={ebook.subtitle}
            onChange={(event) => onChange("subtitle", event.target.value)}
            placeholder="The subtitle as it appears on the item"
            disabled={busy}
            aria-invalid={errors.subtitle ? true : undefined}
            aria-describedby={errors.subtitle ? "catalogue-subtitle-error" : undefined}
          />
          <FieldError field="subtitle" errors={errors} />
        </label>

        <div className="catalogue-field">
          <span className="catalogue-label">
            Creators {requireCreator ? <span className="catalogue-asterisk">*</span> : null}
          </span>
          <span className="catalogue-help">
            Add authors, editors and translators. Leave the authority record blank to link by exact
            name when a matching authority record exists.
          </span>
          {ebook.creators.length === 0 ? (
            <p className="catalogue-help">No creators added yet.</p>
          ) : (
            ebook.creators.map((creator, index) => (
              <div
                key={index}
                className="catalogue-creator-row"
                role="group"
                aria-label={`Creator ${index + 1}`}
                data-testid={`ebook-creator-${index}`}
              >
                <div className="catalogue-form-row">
                  <label className="catalogue-field" htmlFor={`ebook-creator-name-${index}`}>
                    <span className="catalogue-label">Name</span>
                    <input
                      id={`ebook-creator-name-${index}`}
                      className="catalogue-input"
                      type="text"
                      value={creator.name}
                      onChange={(event) => updateCreator(index, { name: event.target.value })}
                      placeholder="Surname, First name"
                      disabled={busy}
                    />
                  </label>
                  <label className="catalogue-field" htmlFor={`ebook-creator-role-${index}`}>
                    <span className="catalogue-label">Role</span>
                    <select
                      id={`ebook-creator-role-${index}`}
                      className="catalogue-input"
                      value={creator.role}
                      onChange={(event) => updateCreator(index, { role: event.target.value })}
                      disabled={busy}
                    >
                      {roleOptions.map((option) => (
                        <option key={option.value} value={option.value}>
                          {option.label}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
                <div className="catalogue-form-row">
                  <label className="catalogue-field" htmlFor={`ebook-creator-affiliation-${index}`}>
                    <span className="catalogue-label">Affiliation (optional)</span>
                    <input
                      id={`ebook-creator-affiliation-${index}`}
                      className="catalogue-input"
                      type="text"
                      value={creator.affiliation}
                      onChange={(event) =>
                        updateCreator(index, { affiliation: event.target.value })
                      }
                      disabled={busy}
                    />
                  </label>
                  <label className="catalogue-field" htmlFor={`ebook-creator-authority-${index}`}>
                    <span className="catalogue-label">Authority record ID (optional)</span>
                    <input
                      id={`ebook-creator-authority-${index}`}
                      className="catalogue-input"
                      type="text"
                      value={creator.authority_record}
                      onChange={(event) =>
                        updateCreator(index, { authority_record: event.target.value })
                      }
                      placeholder="e.g. AUTH-0001"
                      disabled={busy}
                    />
                    <span className="catalogue-help">
                      Use the authority identifier (e.g. AUTH-0001) or numeric record ID. Leave
                      blank to link by exact name when one authority record matches.
                    </span>
                    {creator.authority_record_name ? (
                      <span className="catalogue-help">
                        Linked authority: {creator.authority_record_name}
                      </span>
                    ) : null}
                  </label>
                </div>
                <button
                  type="button"
                  className="catalogue-btn catalogue-btn-outline catalogue-btn-small"
                  onClick={() => removeCreator(index)}
                  disabled={busy}
                >
                  Remove creator
                </button>
              </div>
            ))
          )}
          <button
            type="button"
            className="catalogue-btn catalogue-btn-outline catalogue-btn-small"
            onClick={addCreator}
            disabled={busy}
          >
            Add creator
          </button>
          {creatorError ? (
            <span id="catalogue-creators-error" className="catalogue-error" role="alert">
              ⚠ {creatorError}
            </span>
          ) : null}
        </div>

        <div className="catalogue-form-row">
          <label className="catalogue-field" htmlFor="ebook-carrier">
            <span className="catalogue-label">
              Carrier <span className="catalogue-asterisk">*</span>
            </span>
            <select
              id="ebook-carrier"
              className={inputClass("carrier", errors)}
              value={ebook.carrier}
              onChange={(event) => onChange("carrier", event.target.value)}
              disabled={busy}
              aria-invalid={errors.carrier ? true : undefined}
              aria-describedby={errors.carrier ? "catalogue-carrier-error" : undefined}
            >
              <option value="">Choose a carrier</option>
              {carrierOptions.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
            <FieldError field="carrier" errors={errors} />
          </label>

          <label className="catalogue-field" htmlFor="ebook-file-format">
            <span className="catalogue-label">
              File format <span className="catalogue-asterisk">*</span>
            </span>
            <select
              id="ebook-file-format"
              className={inputClass("file_format", errors)}
              value={ebook.file_format}
              onChange={(event) => onChange("file_format", event.target.value)}
              disabled={busy}
              aria-invalid={errors.file_format ? true : undefined}
              aria-describedby={errors.file_format ? "catalogue-file_format-error" : undefined}
            >
              <option value="">Choose a format</option>
              {fileFormatOptions.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
            <FieldError field="file_format" errors={errors} />
          </label>
        </div>

        <div className="catalogue-form-row">
          <label className="catalogue-field" htmlFor="ebook-publisher">
            <span className="catalogue-label">
              Publisher <span className="catalogue-asterisk">*</span>
            </span>
            <input
              id="ebook-publisher"
              className={inputClass("publisher", errors)}
              type="text"
              value={ebook.publisher}
              onChange={(event) => onChange("publisher", event.target.value)}
              disabled={busy}
              aria-invalid={errors.publisher ? true : undefined}
              aria-describedby={errors.publisher ? "catalogue-publisher-error" : undefined}
            />
            <FieldError field="publisher" errors={errors} />
          </label>

          <label className="catalogue-field" htmlFor="ebook-publication-year">
            <span className="catalogue-label">
              Publication year <span className="catalogue-asterisk">*</span>
            </span>
            <input
              id="ebook-publication-year"
              className={inputClass("publication_year", errors)}
              type="text"
              inputMode="numeric"
              value={ebook.publication_year}
              onChange={(event) => onChange("publication_year", event.target.value)}
              placeholder="e.g. 2024"
              disabled={busy}
              aria-invalid={errors.publication_year ? true : undefined}
              aria-describedby={
                errors.publication_year ? "catalogue-publication_year-error" : undefined
              }
            />
            <span className="catalogue-help">
              Four-digit Gregorian year. Inferred from the publication date when left blank.
            </span>
            <FieldError field="publication_year" errors={errors} />
          </label>
        </div>

        <div className="catalogue-form-row">
          <label className="catalogue-field" htmlFor="ebook-acquisition-model">
            <span className="catalogue-label">
              Acquisition model <span className="catalogue-asterisk">*</span>
            </span>
            <select
              id="ebook-acquisition-model"
              className={inputClass("acquisition_model", errors)}
              value={ebook.acquisition_model}
              onChange={(event) => onChange("acquisition_model", event.target.value)}
              disabled={busy}
              aria-invalid={errors.acquisition_model ? true : undefined}
              aria-describedby={
                errors.acquisition_model ? "catalogue-acquisition_model-error" : undefined
              }
            >
              <option value="">Choose how the library acquired it</option>
              {acquisitionOptions.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
            <span className="catalogue-help">
              Determines who may read the item together with its access scope.
            </span>
            <FieldError field="acquisition_model" errors={errors} />
          </label>

          <label className="catalogue-field" htmlFor="ebook-vendor-url">
            <span className="catalogue-label">Vendor URL</span>
            <input
              id="ebook-vendor-url"
              className={inputClass("vendor_url", errors)}
              type="url"
              value={ebook.vendor_url}
              onChange={(event) => onChange("vendor_url", event.target.value)}
              placeholder="https://vendor.example/book.epub"
              disabled={busy}
              aria-invalid={errors.vendor_url ? true : undefined}
              aria-describedby={errors.vendor_url ? "catalogue-vendor_url-error" : undefined}
            />
            <span className="catalogue-help">
              Provide a vendor URL, or upload a file in the sidebar. One is needed before
              publishing.
            </span>
            <FieldError field="vendor_url" errors={errors} />
          </label>
        </div>

        <label className="catalogue-field" htmlFor="ebook-storage-object-key">
          <span className="catalogue-label">Storage object key (system-generated)</span>
          <input
            id="ebook-storage-object-key"
            className="catalogue-input"
            type="text"
            value={editingResource?.storage_object_key ?? ""}
            placeholder="Assigned automatically when a file is uploaded"
            readOnly
          />
          <span className="catalogue-help">
            Set by the archive when a Digital Archivist uploads the e-book file.
          </span>
        </label>
      </section>

      <section className="catalogue-card" aria-labelledby="ebook-identifiers-heading">
        <h2 id="ebook-identifiers-heading">Identifiers, edition and classification</h2>
        <p className="catalogue-help">Optional metadata that can be added later.</p>
        <div className="catalogue-form-row">
          <label className="catalogue-field" htmlFor="ebook-e-isbn">
            <span className="catalogue-label">e-ISBN</span>
            <input
              id="ebook-e-isbn"
              className="catalogue-input"
              type="text"
              value={ebook.e_isbn}
              onChange={(event) => onChange("e_isbn", event.target.value)}
              disabled={busy}
            />
          </label>
          <label className="catalogue-field" htmlFor="ebook-doi">
            <span className="catalogue-label">DOI</span>
            <input
              id="ebook-doi"
              className="catalogue-input"
              type="text"
              value={ebook.doi}
              onChange={(event) => onChange("doi", event.target.value)}
              disabled={busy}
            />
          </label>
        </div>
        <div className="catalogue-form-row">
          <label className="catalogue-field" htmlFor="ebook-oclc">
            <span className="catalogue-label">OCLC number</span>
            <input
              id="ebook-oclc"
              className="catalogue-input"
              type="text"
              value={ebook.oclc_number}
              onChange={(event) => onChange("oclc_number", event.target.value)}
              disabled={busy}
            />
          </label>
          <label className="catalogue-field" htmlFor="ebook-edition">
            <span className="catalogue-label">Edition statement</span>
            <input
              id="ebook-edition"
              className="catalogue-input"
              type="text"
              value={ebook.edition_statement}
              onChange={(event) => onChange("edition_statement", event.target.value)}
              placeholder="e.g. 2nd ed."
              disabled={busy}
            />
          </label>
        </div>
        <div className="catalogue-form-row">
          <label className="catalogue-field" htmlFor="ebook-ddc">
            <span className="catalogue-label">DDC classification</span>
            <input
              id="ebook-ddc"
              className="catalogue-input"
              type="text"
              value={ebook.ddc_classification}
              onChange={(event) => onChange("ddc_classification", event.target.value)}
              disabled={busy}
            />
          </label>
          <label className="catalogue-field" htmlFor="ebook-lc-call-number">
            <span className="catalogue-label">LC call number</span>
            <input
              id="ebook-lc-call-number"
              className="catalogue-input"
              type="text"
              value={ebook.lc_call_number}
              onChange={(event) => onChange("lc_call_number", event.target.value)}
              disabled={busy}
            />
          </label>
        </div>
        <div className="catalogue-form-row">
          <label className="catalogue-field" htmlFor="ebook-lcsh">
            <span className="catalogue-label">LCSH headings</span>
            <textarea
              id="ebook-lcsh"
              className="catalogue-input"
              rows={3}
              value={ebook.lcsh_headings}
              onChange={(event) => onChange("lcsh_headings", event.target.value)}
              placeholder="One heading per line"
              disabled={busy}
            />
          </label>
          <label className="catalogue-field" htmlFor="ebook-mesh">
            <span className="catalogue-label">MeSH headings</span>
            <textarea
              id="ebook-mesh"
              className="catalogue-input"
              rows={3}
              value={ebook.mesh_headings}
              onChange={(event) => onChange("mesh_headings", event.target.value)}
              placeholder="One heading per line"
              disabled={busy}
            />
          </label>
        </div>
      </section>

      <section className="catalogue-card" aria-labelledby="ebook-summary-heading">
        <h2 id="ebook-summary-heading">Summary and contents</h2>
        <p className="catalogue-help">
          The summary is the longer abstract used in search and indexing. Use Description in Basic
          details for the short blurb shown on the public record page.
        </p>
        <label className="catalogue-field" htmlFor="ebook-summary">
          <span className="catalogue-label">Summary (abstract for indexing)</span>
          <textarea
            id="ebook-summary"
            className="catalogue-input"
            rows={3}
            value={ebook.summary}
            onChange={(event) => onChange("summary", event.target.value)}
            disabled={busy}
          />
          <span className="catalogue-help">
            Indexed for catalogue search. It does not replace the short public Description.
          </span>
        </label>
        <label className="catalogue-field" htmlFor="ebook-table-of-contents">
          <span className="catalogue-label">Table of contents</span>
          <textarea
            id="ebook-table-of-contents"
            className="catalogue-input"
            rows={4}
            value={ebook.table_of_contents}
            onChange={(event) => onChange("table_of_contents", event.target.value)}
            disabled={busy}
          />
        </label>
        <label className="catalogue-field" htmlFor="ebook-related-print-record">
          <span className="catalogue-label">Related print record ID</span>
          <input
            id="ebook-related-print-record"
            className={inputClass("related_print_record", errors)}
            type="text"
            inputMode="numeric"
            value={ebook.related_print_record}
            onChange={(event) => onChange("related_print_record", event.target.value)}
            placeholder="Use when the library owns the print copy"
            disabled={busy}
            aria-invalid={errors.related_print_record ? true : undefined}
            aria-describedby={
              errors.related_print_record ? "catalogue-related_print_record-error" : undefined
            }
          />
          <FieldError field="related_print_record" errors={errors} />
        </label>
      </section>

      <section className="catalogue-card" aria-labelledby="ebook-licence-heading">
        <h2 id="ebook-licence-heading">Licence, circulation and permissions</h2>
        <label className="catalogue-field" htmlFor="ebook-license-statement">
          <span className="catalogue-label">Licence statement</span>
          <input
            id="ebook-license-statement"
            className="catalogue-input"
            type="text"
            value={ebook.license_statement}
            onChange={(event) => onChange("license_statement", event.target.value)}
            disabled={busy}
          />
        </label>
        <div className="catalogue-form-row">
          <label className="catalogue-field" htmlFor="ebook-creative-commons">
            <span className="catalogue-label">Creative Commons URI</span>
            <input
              id="ebook-creative-commons"
              className={inputClass("creative_commons_uri", errors)}
              type="url"
              value={ebook.creative_commons_uri}
              onChange={(event) => onChange("creative_commons_uri", event.target.value)}
              placeholder="https://creativecommons.org/licenses/by/4.0/"
              disabled={busy}
              aria-invalid={errors.creative_commons_uri ? true : undefined}
              aria-describedby={
                errors.creative_commons_uri ? "catalogue-creative_commons_uri-error" : undefined
              }
            />
            <FieldError field="creative_commons_uri" errors={errors} />
          </label>
          <label className="catalogue-field" htmlFor="ebook-vendor-contract">
            <span className="catalogue-label">Vendor contract ID</span>
            <input
              id="ebook-vendor-contract"
              className="catalogue-input"
              type="text"
              value={ebook.vendor_contract_id}
              onChange={(event) => onChange("vendor_contract_id", event.target.value)}
              disabled={busy}
            />
          </label>
        </div>
        <div className="catalogue-form-row">
          <label className="catalogue-field" htmlFor="ebook-concurrent-users">
            <span className="catalogue-label">Concurrent user limit</span>
            <input
              id="ebook-concurrent-users"
              className={inputClass("concurrent_user_limit", errors)}
              type="text"
              inputMode="numeric"
              value={ebook.concurrent_user_limit}
              onChange={(event) => onChange("concurrent_user_limit", event.target.value)}
              disabled={busy}
              aria-invalid={errors.concurrent_user_limit ? true : undefined}
              aria-describedby={
                errors.concurrent_user_limit ? "catalogue-concurrent_user_limit-error" : undefined
              }
            />
            <FieldError field="concurrent_user_limit" errors={errors} />
          </label>
          <label className="catalogue-field" htmlFor="ebook-loan-period">
            <span className="catalogue-label">Loan period (days)</span>
            <input
              id="ebook-loan-period"
              className={inputClass("loan_period_days", errors)}
              type="text"
              inputMode="numeric"
              value={ebook.loan_period_days}
              onChange={(event) => onChange("loan_period_days", event.target.value)}
              disabled={busy}
              aria-invalid={errors.loan_period_days ? true : undefined}
              aria-describedby={
                errors.loan_period_days ? "catalogue-loan_period_days-error" : undefined
              }
            />
            <FieldError field="loan_period_days" errors={errors} />
          </label>
        </div>
        <div className="catalogue-form-row">
          <TriStateSelect
            id="ebook-drm-enabled"
            field="drm_enabled"
            label="DRM enabled"
            value={ebook.drm_enabled}
            onChange={(value) => onChange("drm_enabled", value)}
            disabled={busy}
            errors={errors}
          />
          <TriStateSelect
            id="ebook-offline-download"
            field="offline_download_allowed"
            label="Offline download allowed"
            value={ebook.offline_download_allowed}
            onChange={(value) => onChange("offline_download_allowed", value)}
            disabled={busy}
            errors={errors}
          />
        </div>
        <div className="catalogue-form-row">
          <TriStateSelect
            id="ebook-printing-allowed"
            field="printing_allowed"
            label="Printing allowed"
            value={ebook.printing_allowed}
            onChange={(value) => onChange("printing_allowed", value)}
            disabled={busy}
            errors={errors}
          />
          <label className="catalogue-field" htmlFor="ebook-copy-quota">
            <span className="catalogue-label">Copy quota</span>
            <input
              id="ebook-copy-quota"
              className={inputClass("copy_quota", errors)}
              type="text"
              inputMode="numeric"
              value={ebook.copy_quota}
              onChange={(event) => onChange("copy_quota", event.target.value)}
              disabled={busy}
              aria-invalid={errors.copy_quota ? true : undefined}
              aria-describedby={errors.copy_quota ? "catalogue-copy_quota-error" : undefined}
            />
            <FieldError field="copy_quota" errors={errors} />
          </label>
        </div>
        <div className="catalogue-form-row">
          <label className="catalogue-field" htmlFor="ebook-embargo-start">
            <span className="catalogue-label">Embargo start date</span>
            <input
              id="ebook-embargo-start"
              className={inputClass("embargo_start_date", errors)}
              type="date"
              value={ebook.embargo_start_date}
              onChange={(event) => onChange("embargo_start_date", event.target.value)}
              disabled={busy}
              aria-invalid={errors.embargo_start_date ? true : undefined}
              aria-describedby={
                errors.embargo_start_date ? "catalogue-embargo_start_date-error" : undefined
              }
            />
            <FieldError field="embargo_start_date" errors={errors} />
          </label>
          <label className="catalogue-field" htmlFor="ebook-subscription-expiry">
            <span className="catalogue-label">Subscription expiry date</span>
            <input
              id="ebook-subscription-expiry"
              className={inputClass("subscription_expiry_date", errors)}
              type="date"
              value={ebook.subscription_expiry_date}
              onChange={(event) => onChange("subscription_expiry_date", event.target.value)}
              disabled={busy}
              aria-invalid={errors.subscription_expiry_date ? true : undefined}
              aria-describedby={
                errors.subscription_expiry_date
                  ? "catalogue-subscription_expiry_date-error"
                  : undefined
              }
            />
            <FieldError field="subscription_expiry_date" errors={errors} />
          </label>
        </div>
        <label className="catalogue-field" htmlFor="ebook-cover-image-reference">
          <span className="catalogue-label">Cover image reference</span>
          <input
            id="ebook-cover-image-reference"
            className="catalogue-input"
            type="text"
            value={ebook.cover_image_reference}
            onChange={(event) => onChange("cover_image_reference", event.target.value)}
            disabled={busy}
          />
        </label>
      </section>

      <section className="catalogue-card" aria-labelledby="ebook-accessibility-heading">
        <h2 id="ebook-accessibility-heading">Accessibility metadata</h2>
        <div className="catalogue-form-row">
          <TriStateSelect
            id="ebook-screen-reader-ready"
            field="screen_reader_ready"
            label="Screen-reader ready"
            value={ebook.screen_reader_ready}
            onChange={(value) => onChange("screen_reader_ready", value)}
            disabled={busy}
            errors={errors}
          />
          <TriStateSelect
            id="ebook-has-alt-text"
            field="has_alt_text"
            label="Alt text present"
            value={ebook.has_alt_text}
            onChange={(value) => onChange("has_alt_text", value)}
            disabled={busy}
            errors={errors}
          />
        </div>
        <div className="catalogue-form-row">
          <TriStateSelect
            id="ebook-tagged-pdf"
            field="tagged_pdf"
            label="Tagged PDF"
            value={ebook.tagged_pdf}
            onChange={(value) => onChange("tagged_pdf", value)}
            disabled={busy}
            errors={errors}
          />
          <label className="catalogue-field" htmlFor="ebook-wcag-level">
            <span className="catalogue-label">WCAG level</span>
            <select
              id="ebook-wcag-level"
              className="catalogue-input"
              value={ebook.wcag_level}
              onChange={(event) => onChange("wcag_level", event.target.value)}
              disabled={busy}
            >
              <option value="">Not specified</option>
              {wcagOptions.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>
        </div>
      </section>
    </>
  )
}
