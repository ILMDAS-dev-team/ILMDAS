"use client"

import Image from "next/image"
import Link from "next/link"
import { useCallback, useEffect, useState } from "react"
import { BarcodeScanner } from "@/components/BarcodeScanner"
import { apiBaseUrl } from "@/lib/api"
import { errorMessage } from "@/lib/apiErrors"
import {
  cancelBorrowingRequest,
  createBorrowingRequest,
  fetchMyCirculation,
  identifyPhysicalItem,
  type BorrowingRequest,
  type Fine,
  type Loan,
  type MemberCirculation as MemberCirculationData,
  type PhysicalItem,
} from "@/lib/circulation"
import { useAuth } from "@/context/AuthContext"
import styles from "@/components/circulation.module.css"

type Tab = "borrow" | "mine"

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

function statusClass(status: string): string {
  if (status === "overdue" || status === "rejected") return styles.badgeDanger
  if (status === "pending" || status === "active") return styles.badgePending
  return styles.badgeOk
}

function Cover({ item, size = 54 }: { item: PhysicalItem; size?: number }) {
  if (!item.resource_has_cover) return null
  return (
    <Image
      className={styles.cover}
      src={`${apiBaseUrl()}/api/v1/catalogue/items/${item.resource}/cover/`}
      alt=""
      width={size}
      height={size}
      unoptimized
    />
  )
}

function LoanTable({ loans, history = false }: { loans: Loan[]; history?: boolean }) {
  return (
    <div className={styles.tableWrap}>
      <table className={styles.table}>
        <caption className="visually-hidden">
          {history ? "Borrowing history" : "Current loans"}
        </caption>
        <thead>
          <tr>
            <th scope="col">Book</th>
            <th scope="col">Borrowed</th>
            <th scope="col">{history ? "Returned" : "Due"}</th>
            <th scope="col">Status</th>
            {history ? <th scope="col">Fine</th> : null}
          </tr>
        </thead>
        <tbody>
          {loans.map((loan) => (
            <tr key={loan.id}>
              <td>
                <span className={styles.bookCell}>
                  <Cover item={loan.item} />
                  <span>
                    <strong>{loan.item.resource_title}</strong>
                    <small>{loan.item.resource_creator || "Unknown author"}</small>
                    <small>{loan.item.barcode}</small>
                  </span>
                </span>
              </td>
              <td>{formatDate(loan.borrowing_date)}</td>
              <td>
                {history ? formatDate(loan.actual_return_date) : formatDate(loan.due_date)}
                {!history && loan.overdue_days > 0 ? (
                  <small className={styles.dangerText}>{loan.overdue_days} day(s) overdue</small>
                ) : null}
              </td>
              <td>
                <span className={`${styles.badge} ${statusClass(loan.status)}`}>
                  {loan.status_label}
                </span>
              </td>
              {history ? (
                <td>{loan.fine_total !== "0.00" ? `ETB ${loan.fine_total}` : "—"}</td>
              ) : null}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function RequestList({
  requests,
  onCancel,
  busy,
}: {
  requests: BorrowingRequest[]
  onCancel?: (request: BorrowingRequest) => void
  busy?: boolean
}) {
  return (
    <ul className={styles.list}>
      {requests.map((request) => (
        <li key={request.id} className={styles.listItem}>
          <span>
            <strong>{request.item.resource_title}</strong>
            <small>
              {request.item.barcode} · Requested {formatDate(request.request_date)}
            </small>
            {request.rejection_reason ? (
              <small className={styles.dangerText}>Reason: {request.rejection_reason}</small>
            ) : null}
          </span>
          <span className={styles.listActions}>
            <span className={`${styles.badge} ${statusClass(request.status)}`}>
              {request.status_label}
            </span>
            {onCancel && request.status === "pending" ? (
              <button
                type="button"
                className={styles.linkButton}
                onClick={() => onCancel(request)}
                disabled={busy}
              >
                Cancel
              </button>
            ) : null}
          </span>
        </li>
      ))}
    </ul>
  )
}

function FineList({ fines }: { fines: Fine[] }) {
  return (
    <ul className={styles.list}>
      {fines.map((fine) => (
        <li key={fine.id} className={styles.listItem}>
          <span>
            <strong>
              ETB {fine.amount} · {fine.kind_label}
            </strong>
            <small>
              {fine.item.resource_title} · {fine.reason}
            </small>
            <small>Recorded {formatDateTime(fine.created_at)}</small>
          </span>
          <span className={`${styles.badge} ${statusClass(fine.payment_status)}`}>
            {fine.status_label}
          </span>
        </li>
      ))}
    </ul>
  )
}

export function MemberCirculation() {
  const { user, loading: authLoading } = useAuth()
  const [tab, setTab] = useState<Tab>("borrow")
  const [barcode, setBarcode] = useState("")
  const [item, setItem] = useState<PhysicalItem | null>(null)
  const [identifyError, setIdentifyError] = useState("")
  const [identifying, setIdentifying] = useState(false)
  const [requesting, setRequesting] = useState(false)
  const [requestMessage, setRequestMessage] = useState("")
  const [data, setData] = useState<MemberCirculationData | null>(null)
  const [dataError, setDataError] = useState("")
  const [dataLoading, setDataLoading] = useState(false)

  const loadMine = useCallback(async () => {
    setDataLoading(true)
    setDataError("")
    try {
      setData(await fetchMyCirculation())
    } catch (caught) {
      setDataError(errorMessage(caught, "Could not load your circulation records."))
    } finally {
      setDataLoading(false)
    }
  }, [])

  useEffect(() => {
    if (!authLoading && user) void loadMine()
  }, [authLoading, user, loadMine])

  async function onBarcode(value: string) {
    setBarcode(value)
    setIdentifyError("")
    setRequestMessage("")
    setItem(null)
    setIdentifying(true)
    try {
      setItem(await identifyPhysicalItem(value))
    } catch (caught) {
      setIdentifyError(errorMessage(caught, "That barcode could not be found."))
    } finally {
      setIdentifying(false)
    }
  }

  async function requestItem() {
    if (!item) return
    setRequesting(true)
    setRequestMessage("")
    setIdentifyError("")
    try {
      await createBorrowingRequest(item.id)
      setRequestMessage("Your request is pending. Take the book to the library desk for approval.")
      setItem(null)
      setBarcode("")
      await loadMine()
    } catch (caught) {
      setIdentifyError(errorMessage(caught, "The borrowing request could not be submitted."))
    } finally {
      setRequesting(false)
    }
  }

  async function cancelRequest(request: BorrowingRequest) {
    setRequesting(true)
    setRequestMessage("")
    try {
      await cancelBorrowingRequest(request.id)
      setRequestMessage("Your request was cancelled.")
      await loadMine()
    } catch (caught) {
      setRequestMessage(errorMessage(caught, "The request could not be cancelled."))
    } finally {
      setRequesting(false)
    }
  }

  const pendingForItem = Boolean(
    item && data?.pending_requests.some((request) => request.item.id === item.id)
  )
  const canRequest = Boolean(
    item &&
    item.status === "available" &&
    item.loanable &&
    !pendingForItem &&
    data?.eligibility.can_borrow
  )

  if (authLoading) return <p>Loading…</p>

  if (!user) {
    return (
      <section className={`simple-page ${styles.page}`}>
        <h1>Circulation</h1>
        <p>
          <Link href="/login?next=/circulation">Sign in</Link> to scan a book and request it.
        </p>
      </section>
    )
  }

  return (
    <section className={`simple-page ${styles.page}`}>
      <header className={styles.header}>
        <div>
          <h1>Circulation</h1>
          <p>Scan a physical book, request it, and follow your loans and fines.</p>
        </div>
      </header>

      <div className={styles.tabs} role="tablist" aria-label="Circulation">
        <button
          type="button"
          role="tab"
          aria-selected={tab === "borrow"}
          className={tab === "borrow" ? styles.tabActive : styles.tab}
          onClick={() => setTab("borrow")}
        >
          Scan & request
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "mine"}
          className={tab === "mine" ? styles.tabActive : styles.tab}
          onClick={() => {
            setTab("mine")
            if (!data) void loadMine()
          }}
        >
          My circulation
        </button>
      </div>

      {tab === "borrow" ? (
        <div className={styles.panel} role="tabpanel">
          {data ? (
            <p className={data.eligibility.can_borrow ? styles.success : styles.alert}>
              {data.eligibility.can_borrow
                ? `You can borrow ${Math.max(
                    data.eligibility.loan_limit - data.eligibility.active_loans,
                    0
                  )} more item(s) on your plan.`
                : data.eligibility.reason}
            </p>
          ) : null}

          <BarcodeScanner onBarcode={onBarcode} busy={identifying || requesting} />

          {identifying ? <p role="status">Looking up the barcode…</p> : null}
          {identifyError ? (
            <p role="alert" className={styles.alert}>
              {identifyError}
            </p>
          ) : null}
          {requestMessage ? (
            <p role="status" className={styles.success}>
              {requestMessage}
            </p>
          ) : null}

          {item ? (
            <article className={styles.itemCard}>
              <div className={styles.itemHead}>
                <Cover item={item} size={76} />
                <div>
                  <h2>{item.resource_title}</h2>
                  <p>{item.resource_creator || "Unknown author"}</p>
                  <p className={styles.muted}>
                    {item.resource_identifier} · {barcode || item.barcode}
                  </p>
                </div>
                <span className={`${styles.badge} ${statusClass(item.status)}`}>
                  {item.status_label}
                </span>
              </div>
              <dl className={styles.details}>
                <div>
                  <dt>Call number</dt>
                  <dd>{item.call_number || "—"}</dd>
                </div>
                <div>
                  <dt>Location</dt>
                  <dd>{item.location || "—"}</dd>
                </div>
                <div>
                  <dt>Borrowable</dt>
                  <dd>{item.loanable ? "Yes" : "No"}</dd>
                </div>
              </dl>

              {item.status !== "available" ? (
                <p className={styles.alert}>
                  This copy is {item.status_label.toLowerCase()} and cannot be requested now.
                </p>
              ) : !item.loanable ? (
                <p className={styles.alert}>This copy is reference-only and cannot be borrowed.</p>
              ) : pendingForItem ? (
                <p className={styles.alert}>You already have a pending request for this copy.</p>
              ) : data && !data.eligibility.can_borrow ? (
                <p className={styles.alert}>{data.eligibility.reason}</p>
              ) : (
                <button
                  type="button"
                  className={`button button--dark ${styles.primary}`}
                  onClick={() => void requestItem()}
                  disabled={!canRequest || requesting}
                >
                  {requesting ? "Submitting…" : "Request to borrow"}
                </button>
              )}
            </article>
          ) : null}
        </div>
      ) : (
        <div className={styles.panel} role="tabpanel">
          {requestMessage ? (
            <p role="status" className={styles.success}>
              {requestMessage}
            </p>
          ) : null}
          {dataLoading ? <p role="status">Loading your circulation…</p> : null}
          {dataError ? (
            <div role="alert" className={styles.alert}>
              <p>{dataError}</p>
              <button type="button" className={styles.linkButton} onClick={() => void loadMine()}>
                Try again
              </button>
            </div>
          ) : null}
          {data ? (
            <>
              <section className={styles.section}>
                <h2>Current loans</h2>
                {data.active_loans.length === 0 ? (
                  <p className={styles.empty}>You have no items on loan.</p>
                ) : (
                  <LoanTable loans={data.active_loans} />
                )}
              </section>

              <section className={styles.section}>
                <h2>Borrowing requests</h2>
                {data.pending_requests.length === 0 ? (
                  <p className={styles.empty}>You have no pending requests.</p>
                ) : (
                  <RequestList
                    requests={data.pending_requests}
                    onCancel={(request) => void cancelRequest(request)}
                    busy={requesting}
                  />
                )}
                {data.request_history.length ? (
                  <>
                    <h3>Past requests</h3>
                    <RequestList requests={data.request_history} />
                  </>
                ) : null}
              </section>

              <section className={styles.section}>
                <h2>Fines</h2>
                {data.unpaid_fines.length === 0 ? (
                  <p className={styles.empty}>You have no unpaid fines.</p>
                ) : (
                  <FineList fines={data.unpaid_fines} />
                )}
                {data.fine_history.length ? (
                  <>
                    <h3>Fine history</h3>
                    <FineList fines={data.fine_history} />
                  </>
                ) : null}
              </section>

              <section className={styles.section}>
                <h2>Borrowing history</h2>
                {data.loan_history.length === 0 ? (
                  <p className={styles.empty}>You have no past loans yet.</p>
                ) : (
                  <LoanTable loans={data.loan_history} history />
                )}
              </section>
            </>
          ) : null}
        </div>
      )}
    </section>
  )
}
