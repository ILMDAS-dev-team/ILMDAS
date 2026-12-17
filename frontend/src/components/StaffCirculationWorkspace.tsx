"use client"

import { FormEvent, useCallback, useEffect, useMemo, useState } from "react"
import { BarcodeScanner } from "@/components/BarcodeScanner"
import { errorMessage } from "@/lib/apiErrors"
import {
  approveBorrowingRequest,
  confirmReturn,
  createFine,
  downloadLabels,
  downloadQr,
  fetchActiveLoans,
  fetchBorrowingRequests,
  fetchCirculationDashboard,
  fetchFines,
  fetchLabelPdf,
  fetchPhysicalItems,
  fetchQrImage,
  fetchReturnHistory,
  fetchReturnPreview,
  openPdf,
  payFine,
  rejectBorrowingRequest,
  waiveFine,
  type BorrowingRequest,
  type CirculationDashboard,
  type Fine,
  type FineKind,
  type Loan,
  type PhysicalItem,
  type ReturnCondition,
  type ReturnPreview,
} from "@/lib/circulation"
import styles from "@/app/(staff)/staff/circulation/circulation.module.css"

type Tab = "dashboard" | "requests" | "loans" | "returns" | "history" | "fines" | "labels"

const TABS: { key: Tab; label: string }[] = [
  { key: "dashboard", label: "Dashboard" },
  { key: "requests", label: "Requests" },
  { key: "loans", label: "Active loans" },
  { key: "returns", label: "Returns" },
  { key: "history", label: "Return history" },
  { key: "fines", label: "Fines" },
  { key: "labels", label: "QR labels" },
]

function formatDate(value: string | null): string {
  if (!value) return "—"
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? "—" : date.toLocaleDateString()
}

function formatDateTime(value: string | null): string {
  if (!value) return "—"
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? "—" : date.toLocaleString()
}

function Badge({ status, label }: { status: string; label: string }) {
  const tone =
    status === "overdue" || status === "rejected" || status === "unpaid"
      ? styles.badgeDanger
      : status === "pending" || status === "active"
        ? styles.badgePending
        : styles.badgeOk
  return <span className={`${styles.badge} ${tone}`}>{label}</span>
}

function PanelError({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div role="alert" className={styles.alert}>
      <p>{message}</p>
      <button type="button" className={styles.linkButton} onClick={onRetry}>
        Try again
      </button>
    </div>
  )
}

function Loading({ label }: { label: string }) {
  return <p role="status">{label}</p>
}

// ---- Dashboard ------------------------------------------------------------------

function StatCard({
  label,
  value,
  hint,
}: {
  label: string
  value: number | string
  hint?: string
}) {
  return (
    <div className={styles.stat}>
      <span className={styles.statValue}>{value}</span>
      <span className={styles.statLabel}>{label}</span>
      {hint ? <span className={styles.statHint}>{hint}</span> : null}
    </div>
  )
}

function DashboardPanel() {
  const [data, setData] = useState<CirculationDashboard | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState("")

  const load = useCallback(async () => {
    setLoading(true)
    setError("")
    try {
      setData(await fetchCirculationDashboard())
    } catch (caught) {
      setError(errorMessage(caught, "Could not load the circulation dashboard."))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  if (loading) return <Loading label="Loading circulation…" />
  if (error) return <PanelError message={error} onRetry={() => void load()} />
  if (!data) return null

  return (
    <>
      <div className={styles.stats}>
        <StatCard label="Pending requests" value={data.pending_requests} />
        <StatCard label="Active loans" value={data.active_loans} />
        <StatCard label="Overdue" value={data.overdue_loans} hint="Needs follow-up" />
        <StatCard label="Returned today" value={data.returned_today} />
        <StatCard
          label="Unpaid fines"
          value={data.unpaid_fines}
          hint={`ETB ${data.unpaid_fine_total}`}
        />
        <StatCard
          label="Available copies"
          value={data.available_items}
          hint={`${data.total_items} total`}
        />
      </div>

      <div className={styles.twoColumns}>
        <section className={styles.section}>
          <h2>Latest requests</h2>
          {data.recent_requests.length === 0 ? (
            <p className={styles.empty}>No borrowing requests yet.</p>
          ) : (
            <ul className={styles.list}>
              {data.recent_requests.map((request) => (
                <li key={request.id} className={styles.listItem}>
                  <span>
                    <strong>{request.item.resource_title}</strong>
                    <small>
                      {request.member_name} · {request.item.barcode}
                    </small>
                    <small>{formatDateTime(request.request_date)}</small>
                  </span>
                  <Badge status={request.status} label={request.status_label} />
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className={styles.section}>
          <h2>Returns today</h2>
          {data.recent_returns.length === 0 ? (
            <p className={styles.empty}>No returns recorded today.</p>
          ) : (
            <ul className={styles.list}>
              {data.recent_returns.map((loan) => (
                <li key={loan.id} className={styles.listItem}>
                  <span>
                    <strong>{loan.item.resource_title}</strong>
                    <small>
                      {loan.member_name} · {loan.item.barcode}
                    </small>
                    <small>{formatDateTime(loan.actual_return_date)}</small>
                  </span>
                  <Badge status={loan.status} label={loan.status_label} />
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </>
  )
}

// ---- Requests -------------------------------------------------------------------

function RequestsPanel() {
  const [status, setStatus] = useState("pending")
  const [requests, setRequests] = useState<BorrowingRequest[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState("")
  const [busyId, setBusyId] = useState<number | null>(null)
  const [actionError, setActionError] = useState("")
  const [reasonFor, setReasonFor] = useState<number | null>(null)
  const [reason, setReason] = useState("")

  const load = useCallback(async () => {
    setLoading(true)
    setError("")
    try {
      setRequests(await fetchBorrowingRequests({ status: status || undefined }))
    } catch (caught) {
      setError(errorMessage(caught, "Could not load borrowing requests."))
    } finally {
      setLoading(false)
    }
  }, [status])

  useEffect(() => {
    void load()
  }, [load])

  async function run(id: number, action: () => Promise<unknown>) {
    setBusyId(id)
    setActionError("")
    try {
      await action()
      setReasonFor(null)
      setReason("")
      await load()
    } catch (caught) {
      setActionError(errorMessage(caught, "The request could not be updated."))
    } finally {
      setBusyId(null)
    }
  }

  return (
    <section className={styles.section}>
      <div className={styles.toolbar}>
        <div>
          <h2>Borrowing requests</h2>
          <p className={styles.muted}>Approve to create a loan, or reject with a reason.</p>
        </div>
        <label className={styles.inlineField}>
          Status
          <select value={status} onChange={(event) => setStatus(event.target.value)}>
            <option value="pending">Pending</option>
            <option value="approved">Approved</option>
            <option value="rejected">Rejected</option>
            <option value="cancelled">Cancelled</option>
            <option value="">All</option>
          </select>
        </label>
      </div>

      {actionError ? (
        <p role="alert" className={styles.alert}>
          {actionError}
        </p>
      ) : null}
      {loading ? <Loading label="Loading requests…" /> : null}
      {error ? <PanelError message={error} onRetry={() => void load()} /> : null}
      {!loading && !error && requests.length === 0 ? (
        <p className={styles.empty}>No requests match this filter.</p>
      ) : null}

      <ul className={styles.list}>
        {requests.map((request) => (
          <li key={request.id} className={styles.listItem}>
            <span>
              <strong>{request.item.resource_title}</strong>
              <small>
                {request.member_name} ({request.member_number}) · {request.item.barcode}
              </small>
              <small>Requested {formatDateTime(request.request_date)}</small>
              {request.rejection_reason ? (
                <small className={styles.dangerText}>Reason: {request.rejection_reason}</small>
              ) : null}
            </span>
            <span className={styles.listActions}>
              <Badge status={request.status} label={request.status_label} />
              {request.status === "pending" ? (
                <>
                  <button
                    type="button"
                    className="button button--dark"
                    disabled={busyId === request.id}
                    onClick={() => void run(request.id, () => approveBorrowingRequest(request.id))}
                  >
                    Approve
                  </button>
                  <button
                    type="button"
                    className={styles.linkButton}
                    disabled={busyId === request.id}
                    onClick={() => {
                      setReasonFor(reasonFor === request.id ? null : request.id)
                      setReason("")
                    }}
                  >
                    Reject
                  </button>
                </>
              ) : null}
            </span>
            {reasonFor === request.id ? (
              <form
                className={styles.inlineForm}
                aria-label={`Reject request for ${request.item.resource_title}`}
                onSubmit={(event: FormEvent<HTMLFormElement>) => {
                  event.preventDefault()
                  if (!reason.trim()) {
                    setActionError("Give a reason for rejecting the request.")
                    return
                  }
                  void run(request.id, () => rejectBorrowingRequest(request.id, reason.trim()))
                }}
              >
                <label>
                  Reason
                  <input
                    value={reason}
                    onChange={(event) => setReason(event.target.value)}
                    disabled={busyId === request.id}
                  />
                </label>
                <button
                  type="submit"
                  className="button button--dark"
                  disabled={busyId === request.id || !reason.trim()}
                >
                  Confirm rejection
                </button>
              </form>
            ) : null}
          </li>
        ))}
      </ul>
    </section>
  )
}

// ---- Active loans ---------------------------------------------------------------

function LoanList({ loans, showReturned = false }: { loans: Loan[]; showReturned?: boolean }) {
  return (
    <div className={styles.tableWrap}>
      <table className={styles.table}>
        <thead>
          <tr>
            <th scope="col">Book</th>
            <th scope="col">Borrower</th>
            <th scope="col">Borrowed</th>
            <th scope="col">{showReturned ? "Returned" : "Due"}</th>
            <th scope="col">Status</th>
            <th scope="col">Fines</th>
          </tr>
        </thead>
        <tbody>
          {loans.map((loan) => (
            <tr key={loan.id}>
              <td>
                <strong>{loan.item.resource_title}</strong>
                <small className={styles.blockText}>{loan.item.barcode}</small>
              </td>
              <td>
                {loan.member_name}
                <small className={styles.blockText}>{loan.member_number}</small>
              </td>
              <td>{formatDate(loan.borrowing_date)}</td>
              <td>
                {showReturned ? formatDate(loan.actual_return_date) : formatDate(loan.due_date)}
                {!showReturned && loan.overdue_days > 0 ? (
                  <small className={styles.dangerText}>{loan.overdue_days} day(s) overdue</small>
                ) : null}
              </td>
              <td>
                <Badge status={loan.status} label={loan.status_label} />
              </td>
              <td>{loan.fine_total === "0.00" ? "—" : `ETB ${loan.fine_total}`}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function LoansPanel() {
  const [loans, setLoans] = useState<Loan[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState("")

  const load = useCallback(async () => {
    setLoading(true)
    setError("")
    try {
      setLoans(await fetchActiveLoans())
    } catch (caught) {
      setError(errorMessage(caught, "Could not load active loans."))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  return (
    <section className={styles.section}>
      <div className={styles.toolbar}>
        <div>
          <h2>Active loans</h2>
          <p className={styles.muted}>Copies currently with members, oldest due date first.</p>
        </div>
        <button type="button" className="button button--dark" onClick={() => void load()}>
          Refresh
        </button>
      </div>
      {loading ? <Loading label="Loading active loans…" /> : null}
      {error ? <PanelError message={error} onRetry={() => void load()} /> : null}
      {!loading && !error && loans.length === 0 ? (
        <p className={styles.empty}>No copies are on loan.</p>
      ) : null}
      {loans.length ? <LoanList loans={loans} /> : null}
    </section>
  )
}

// ---- Returns --------------------------------------------------------------------

const CONDITIONS: { value: ReturnCondition; label: string }[] = [
  { value: "good", label: "Good condition" },
  { value: "damaged", label: "Damaged" },
  { value: "lost", label: "Lost" },
]

function ReturnsPanel() {
  const [preview, setPreview] = useState<ReturnPreview | null>(null)
  const [condition, setCondition] = useState<ReturnCondition>("good")
  const [notes, setNotes] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [message, setMessage] = useState("")

  async function lookUp(value: string) {
    setBusy(true)
    setError("")
    setMessage("")
    setPreview(null)
    try {
      setPreview(await fetchReturnPreview(value))
    } catch (caught) {
      setError(errorMessage(caught, "That returned copy could not be identified."))
    } finally {
      setBusy(false)
    }
  }

  async function onConfirm() {
    if (!preview) return
    setBusy(true)
    setError("")
    setMessage("")
    try {
      await confirmReturn({ barcode: preview.item.barcode, condition, notes })
      setMessage(
        `Return recorded for ${preview.item.resource_title}. The copy is now ${
          condition === "good"
            ? "available"
            : condition === "damaged"
              ? "in maintenance"
              : "marked missing"
        }.`
      )
      setPreview(null)
      setNotes("")
      setCondition("good")
    } catch (caught) {
      setError(errorMessage(caught, "The return could not be confirmed."))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className={styles.section}>
      <h2>Record a return</h2>
      <p className={styles.muted}>
        Scan the copy&apos;s QR label. Check the borrower and any overdue charge before confirming.
      </p>

      <BarcodeScanner
        onBarcode={(value) => void lookUp(value)}
        busy={busy}
        buttonLabel="Look up return"
        inputId="return-barcode"
        helpText="Scan the returned copy's QR label or type its barcode."
      />

      {busy ? <Loading label="Checking the copy…" /> : null}
      {error ? (
        <p role="alert" className={styles.alert}>
          {error}
        </p>
      ) : null}
      {message ? (
        <p role="status" className={styles.success}>
          {message}
        </p>
      ) : null}

      {preview ? (
        <article className={styles.returnCard}>
          <h3>{preview.item.resource_title}</h3>
          <p className={styles.muted}>
            {preview.item.resource_creator || "Unknown author"} · {preview.item.barcode}
          </p>
          <dl className={styles.details}>
            <div>
              <dt>Borrower</dt>
              <dd>
                {preview.member_name} ({preview.member_number})
              </dd>
            </div>
            <div>
              <dt>Borrowed</dt>
              <dd>{formatDate(preview.loan.borrowing_date)}</dd>
            </div>
            <div>
              <dt>Due</dt>
              <dd>{formatDate(preview.loan.due_date)}</dd>
            </div>
            <div>
              <dt>Overdue</dt>
              <dd>{preview.overdue_days > 0 ? `${preview.overdue_days} day(s)` : "Not overdue"}</dd>
            </div>
            <div>
              <dt>Fine for this return</dt>
              <dd>ETB {preview.fine_due}</dd>
            </div>
            <div>
              <dt>Member&apos;s unpaid fines</dt>
              <dd>ETB {preview.unpaid_fines}</dd>
            </div>
          </dl>

          <div className={styles.returnForm}>
            <label>
              Condition
              <select
                value={condition}
                onChange={(event) => setCondition(event.target.value as ReturnCondition)}
                disabled={busy}
              >
                {CONDITIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Notes
              <input
                value={notes}
                onChange={(event) => setNotes(event.target.value)}
                placeholder="Optional condition notes"
                disabled={busy}
              />
            </label>
            <button
              type="button"
              className="button button--dark"
              onClick={() => void onConfirm()}
              disabled={busy}
            >
              Confirm return
            </button>
          </div>
          <p className={styles.hint}>
            Any overdue fine is recorded automatically from the membership plan. Payment is handled
            separately under Fines.
          </p>
        </article>
      ) : null}
    </section>
  )
}

// ---- Return history -------------------------------------------------------------

function HistoryPanel() {
  const [loans, setLoans] = useState<Loan[]>([])
  const [query, setQuery] = useState("")
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState("")

  const load = useCallback(async (search: string) => {
    setLoading(true)
    setError("")
    try {
      setLoans(await fetchReturnHistory(search || undefined))
    } catch (caught) {
      setError(errorMessage(caught, "Could not load the return history."))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load("")
  }, [load])

  return (
    <section className={styles.section}>
      <div className={styles.toolbar}>
        <div>
          <h2>Return history</h2>
          <p className={styles.muted}>Every copy that has come back, most recent first.</p>
        </div>
        <form
          className={styles.searchForm}
          onSubmit={(event) => {
            event.preventDefault()
            void load(query.trim())
          }}
        >
          <label className="visually-hidden" htmlFor="history-search">
            Search returns
          </label>
          <input
            id="history-search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Member, title or barcode"
          />
          <button type="submit" className="button button--dark">
            Search
          </button>
        </form>
      </div>
      {loading ? <Loading label="Loading return history…" /> : null}
      {error ? <PanelError message={error} onRetry={() => void load(query.trim())} /> : null}
      {!loading && !error && loans.length === 0 ? (
        <p className={styles.empty}>No returns recorded yet.</p>
      ) : null}
      {loans.length ? <LoanList loans={loans} showReturned /> : null}
    </section>
  )
}

// ---- Fines ----------------------------------------------------------------------

function FinesPanel() {
  const [fines, setFines] = useState<Fine[]>([])
  const [paymentStatus, setPaymentStatus] = useState("unpaid")
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState("")
  const [busyId, setBusyId] = useState<number | null>(null)
  const [actionError, setActionError] = useState("")
  const [waiveFor, setWaiveFor] = useState<number | null>(null)
  const [waiveReason, setWaiveReason] = useState("")
  const [loanId, setLoanId] = useState("")
  const [amount, setAmount] = useState("")
  const [reason, setReason] = useState("")
  const [kind, setKind] = useState<FineKind>("damage")
  const [recording, setRecording] = useState(false)
  const [recordMessage, setRecordMessage] = useState("")

  const load = useCallback(async () => {
    setLoading(true)
    setError("")
    try {
      setFines(await fetchFines({ payment_status: paymentStatus || undefined }))
    } catch (caught) {
      setError(errorMessage(caught, "Could not load fines."))
    } finally {
      setLoading(false)
    }
  }, [paymentStatus])

  useEffect(() => {
    void load()
  }, [load])

  async function run(id: number, action: () => Promise<unknown>) {
    setBusyId(id)
    setActionError("")
    try {
      await action()
      setWaiveFor(null)
      setWaiveReason("")
      await load()
    } catch (caught) {
      setActionError(errorMessage(caught, "The fine could not be updated."))
    } finally {
      setBusyId(null)
    }
  }

  async function onRecord(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setActionError("")
    setRecordMessage("")
    setRecording(true)
    try {
      await createFine({
        loan: Number(loanId),
        amount: amount.trim(),
        reason: reason.trim(),
        kind,
      })
      setRecordMessage("The fine was recorded.")
      setLoanId("")
      setAmount("")
      setReason("")
      await load()
    } catch (caught) {
      setActionError(errorMessage(caught, "The fine could not be recorded."))
    } finally {
      setRecording(false)
    }
  }

  return (
    <>
      <section className={styles.section}>
        <div className={styles.toolbar}>
          <div>
            <h2>Fine records</h2>
            <p className={styles.muted}>
              Overdue charges come from the plan. Paying or waiving only records the decision.
            </p>
          </div>
          <label className={styles.inlineField}>
            Status
            <select
              value={paymentStatus}
              onChange={(event) => setPaymentStatus(event.target.value)}
            >
              <option value="unpaid">Unpaid</option>
              <option value="paid">Paid</option>
              <option value="waived">Waived</option>
              <option value="">All</option>
            </select>
          </label>
        </div>

        {actionError ? (
          <p role="alert" className={styles.alert}>
            {actionError}
          </p>
        ) : null}
        {loading ? <Loading label="Loading fines…" /> : null}
        {error ? <PanelError message={error} onRetry={() => void load()} /> : null}
        {!loading && !error && fines.length === 0 ? (
          <p className={styles.empty}>No fines match this filter.</p>
        ) : null}

        <ul className={styles.list}>
          {fines.map((fine) => (
            <li key={fine.id} className={styles.listItem}>
              <span>
                <strong>
                  ETB {fine.amount} · {fine.kind_label}
                </strong>
                <small>
                  {fine.member_name} ({fine.member_number}) · {fine.item.resource_title}
                </small>
                <small>{fine.reason}</small>
                <small>
                  Recorded {formatDateTime(fine.created_at)}
                  {fine.waived_reason ? ` · Waived: ${fine.waived_reason}` : ""}
                </small>
              </span>
              <span className={styles.listActions}>
                <Badge status={fine.payment_status} label={fine.status_label} />
                {fine.payment_status === "unpaid" ? (
                  <>
                    <button
                      type="button"
                      className="button button--dark"
                      disabled={busyId === fine.id}
                      onClick={() => void run(fine.id, () => payFine(fine.id))}
                    >
                      Mark paid
                    </button>
                    <button
                      type="button"
                      className={styles.linkButton}
                      disabled={busyId === fine.id}
                      onClick={() => {
                        setWaiveFor(waiveFor === fine.id ? null : fine.id)
                        setWaiveReason("")
                      }}
                    >
                      Waive
                    </button>
                  </>
                ) : null}
              </span>
              {waiveFor === fine.id ? (
                <form
                  className={styles.inlineForm}
                  aria-label={`Waive fine for ${fine.member_name}`}
                  onSubmit={(event) => {
                    event.preventDefault()
                    if (!waiveReason.trim()) {
                      setActionError("Give a reason for waiving the fine.")
                      return
                    }
                    void run(fine.id, () => waiveFine(fine.id, waiveReason.trim()))
                  }}
                >
                  <label>
                    Waiver reason
                    <input
                      value={waiveReason}
                      onChange={(event) => setWaiveReason(event.target.value)}
                      disabled={busyId === fine.id}
                    />
                  </label>
                  <button
                    type="submit"
                    className="button button--dark"
                    disabled={busyId === fine.id || !waiveReason.trim()}
                  >
                    Confirm waiver
                  </button>
                </form>
              ) : null}
            </li>
          ))}
        </ul>
      </section>

      <section className={styles.section}>
        <h2>Record a damage or other fine</h2>
        <p className={styles.muted}>
          Use the loan ID from the active-loans list. Overdue fines are created automatically on
          return.
        </p>
        {recordMessage ? (
          <p role="status" className={styles.success}>
            {recordMessage}
          </p>
        ) : null}
        <form className={styles.fineForm} onSubmit={onRecord}>
          <label>
            Loan ID
            <input
              type="number"
              min="1"
              value={loanId}
              onChange={(event) => setLoanId(event.target.value)}
              disabled={recording}
              required
            />
          </label>
          <label>
            Amount (ETB)
            <input
              type="number"
              min="0.01"
              step="0.01"
              value={amount}
              onChange={(event) => setAmount(event.target.value)}
              disabled={recording}
              required
            />
          </label>
          <label>
            Kind
            <select
              value={kind}
              onChange={(event) => setKind(event.target.value as FineKind)}
              disabled={recording}
            >
              <option value="damage">Damage</option>
              <option value="other">Other</option>
            </select>
          </label>
          <label className={styles.wideField}>
            Reason
            <input
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              disabled={recording}
              required
            />
          </label>
          <button type="submit" className="button button--dark" disabled={recording}>
            {recording ? "Recording…" : "Record fine"}
          </button>
        </form>
      </section>
    </>
  )
}

// ---- QR labels ------------------------------------------------------------------

function QrPreview({ item }: { item: PhysicalItem }) {
  const [src, setSrc] = useState("")
  const [error, setError] = useState("")

  useEffect(() => {
    let objectUrl = ""
    let cancelled = false
    setSrc("")
    setError("")
    fetchQrImage(item.id, "png")
      .then((blob) => {
        if (cancelled) return
        objectUrl = URL.createObjectURL(blob)
        setSrc(objectUrl)
      })
      .catch((caught) => {
        if (!cancelled) setError(errorMessage(caught, "The QR code could not be loaded."))
      })
    return () => {
      cancelled = true
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [item.id])

  if (error) {
    return (
      <p role="alert" className={styles.alert}>
        {error}
      </p>
    )
  }
  if (!src) return <p role="status">Loading QR…</p>
  return (
    // A blob URL from the authenticated endpoint; next/image cannot optimise it.
    // eslint-disable-next-line @next/next/no-img-element
    <img className={styles.qrImage} src={src} alt={`QR code for ${item.barcode}`} />
  )
}

function LabelsPanel() {
  const [items, setItems] = useState<PhysicalItem[]>([])
  const [query, setQuery] = useState("")
  const [selected, setSelected] = useState<number[]>([])
  const [focusId, setFocusId] = useState<number | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)

  const load = useCallback(async (search: string) => {
    setLoading(true)
    setError("")
    try {
      const rows = await fetchPhysicalItems({ q: search || undefined })
      setItems(rows)
      setFocusId((current) => current ?? rows[0]?.id ?? null)
    } catch (caught) {
      setError(errorMessage(caught, "Could not load physical copies."))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load("")
  }, [load])

  const focused = useMemo(() => items.find((item) => item.id === focusId) ?? null, [items, focusId])

  async function downloadQrFor(item: PhysicalItem, format: "png" | "svg") {
    setBusy(true)
    setError("")
    try {
      downloadQr(await fetchQrImage(item.id, format), item.barcode, format)
    } catch (caught) {
      setError(errorMessage(caught, "The QR code could not be downloaded."))
    } finally {
      setBusy(false)
    }
  }

  async function printPdf(ids: number[]) {
    setBusy(true)
    setError("")
    try {
      openPdf(await fetchLabelPdf(ids))
    } catch (caught) {
      setError(errorMessage(caught, "The label PDF could not be generated."))
    } finally {
      setBusy(false)
    }
  }

  async function downloadPdf(ids: number[]) {
    setBusy(true)
    setError("")
    try {
      downloadLabels(await fetchLabelPdf(ids))
    } catch (caught) {
      setError(errorMessage(caught, "The label PDF could not be downloaded."))
    } finally {
      setBusy(false)
    }
  }

  function toggle(id: number) {
    setSelected((current) =>
      current.includes(id) ? current.filter((value) => value !== id) : [...current, id]
    )
  }

  return (
    <section className={styles.section}>
      <div className={styles.toolbar}>
        <div>
          <h2>Physical copies and QR labels</h2>
          <p className={styles.muted}>
            Each copy keeps one barcode for life, so a reprint always encodes the same item.
          </p>
        </div>
        <form
          className={styles.searchForm}
          onSubmit={(event) => {
            event.preventDefault()
            void load(query.trim())
          }}
        >
          <label className="visually-hidden" htmlFor="label-search">
            Search physical copies
          </label>
          <input
            id="label-search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Title, barcode or call number"
          />
          <button type="submit" className="button button--dark">
            Search
          </button>
        </form>
      </div>

      {error ? (
        <p role="alert" className={styles.alert}>
          {error}
        </p>
      ) : null}
      {loading ? <Loading label="Loading physical copies…" /> : null}

      <div className={styles.labelLayout}>
        <div className={styles.labelList}>
          {!loading && items.length === 0 ? (
            <p className={styles.empty}>No physical copies match this search.</p>
          ) : null}
          <ul className={styles.list}>
            {items.map((item) => (
              <li key={item.id} className={styles.listItem}>
                <span>
                  <strong>{item.resource_title}</strong>
                  <small>
                    {item.barcode} · {item.call_number || "No call number"}
                  </small>
                  <small>
                    {item.location || "No location"} · {item.status_label}
                  </small>
                </span>
                <span className={styles.listActions}>
                  <label className={styles.checkboxLabel}>
                    <input
                      type="checkbox"
                      checked={selected.includes(item.id)}
                      onChange={() => toggle(item.id)}
                      aria-label={`Select ${item.barcode} for bulk print`}
                    />
                    Select
                  </label>
                  <button
                    type="button"
                    className={styles.linkButton}
                    onClick={() => setFocusId(item.id)}
                  >
                    Preview
                  </button>
                </span>
              </li>
            ))}
          </ul>
        </div>

        <aside className={styles.qrPanel} aria-label="QR preview">
          {focused ? (
            <>
              <QrPreview item={focused} />
              <h3>{focused.resource_title}</h3>
              <p className={styles.code}>{focused.barcode}</p>
              <p className={styles.muted}>{focused.call_number || "No call number"}</p>
              <div className={styles.qrActions}>
                <button
                  type="button"
                  className="button button--dark"
                  disabled={busy}
                  onClick={() => void downloadQrFor(focused, "png")}
                >
                  Download PNG
                </button>
                <button
                  type="button"
                  className="button button--dark"
                  disabled={busy}
                  onClick={() => void downloadQrFor(focused, "svg")}
                >
                  Download SVG
                </button>
                <button
                  type="button"
                  className="button button--dark"
                  disabled={busy}
                  onClick={() => void printPdf([focused.id])}
                >
                  Print label
                </button>
              </div>
            </>
          ) : (
            <p className={styles.empty}>Select a copy to preview its label.</p>
          )}

          <div className={styles.bulkActions}>
            <p className={styles.muted}>
              {selected.length} copy(ies) selected for a bulk A4 sheet.
            </p>
            <button
              type="button"
              className="button button--dark"
              disabled={busy || selected.length === 0}
              onClick={() => void printPdf(selected)}
            >
              Print selected labels
            </button>
            <button
              type="button"
              className="button button--dark"
              disabled={busy || selected.length === 0}
              onClick={() => void downloadPdf(selected)}
            >
              Download selected PDF
            </button>
          </div>
        </aside>
      </div>
    </section>
  )
}

// ---- Page -----------------------------------------------------------------------

export function StaffCirculationWorkspace() {
  const [tab, setTab] = useState<Tab>("dashboard")

  return (
    <section className={`simple-page ${styles.page}`}>
      <header className={styles.header}>
        <div>
          <h1>Circulation</h1>
          <p>Requests, loans, returns, fines and QR labels for physical copies.</p>
        </div>
      </header>

      <nav className={styles.tabs} aria-label="Circulation sections">
        {TABS.map((item) => (
          <button
            key={item.key}
            type="button"
            aria-current={tab === item.key ? "page" : undefined}
            className={tab === item.key ? styles.tabActive : styles.tab}
            onClick={() => setTab(item.key)}
          >
            {item.label}
          </button>
        ))}
      </nav>

      {tab === "dashboard" ? <DashboardPanel /> : null}
      {tab === "requests" ? <RequestsPanel /> : null}
      {tab === "loans" ? <LoansPanel /> : null}
      {tab === "returns" ? <ReturnsPanel /> : null}
      {tab === "history" ? <HistoryPanel /> : null}
      {tab === "fines" ? <FinesPanel /> : null}
      {tab === "labels" ? <LabelsPanel /> : null}
    </section>
  )
}
