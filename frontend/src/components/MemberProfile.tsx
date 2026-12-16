"use client"

import Link from "next/link"
import { useCallback, useEffect, useRef, useState } from "react"
import { useAuth } from "@/context/AuthContext"
import { ApiRequestError, errorMessage } from "@/lib/apiErrors"
import { fetchMyProfile, type MyProfile, type ProfileLoan } from "@/lib/profile"

function formatDate(value: string): string {
  return new Date(value).toLocaleDateString()
}

function LoanTable({
  loans,
  label,
  returned,
}: {
  loans: ProfileLoan[]
  label: string
  returned: boolean
}) {
  return (
    <table aria-label={label}>
      <thead>
        <tr>
          <th scope="col">Title</th>
          <th scope="col">Borrowed</th>
          <th scope="col">{returned ? "Returned" : "Due"}</th>
        </tr>
      </thead>
      <tbody>
        {loans.map((loan) => (
          <tr key={loan.id}>
            <td>{loan.title}</td>
            <td>{formatDate(loan.borrowed_at)}</td>
            <td>
              {returned
                ? loan.returned_at
                  ? formatDate(loan.returned_at)
                  : "Not returned"
                : formatDate(loan.due_at)}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function ProfileDetails({ profile }: { profile: MyProfile }) {
  const { account, isMember, member, subscription, loans } = profile
  const name = [account.first_name, account.last_name].filter(Boolean).join(" ") || account.username

  return (
    <>
      <h2>Account</h2>
      <dl>
        <dt>Name</dt>
        <dd>{name}</dd>
        <dt>Username</dt>
        <dd>{account.username}</dd>
        <dt>Email</dt>
        <dd>{account.email || "—"}</dd>
      </dl>

      <h2>Membership</h2>
      {member ? (
        <dl>
          <dt>Member number</dt>
          <dd>{member.member_number}</dd>
          <dt>Digital ID</dt>
          <dd>{member.digital_id}</dd>
          <dt>Category</dt>
          <dd>{member.category_name || member.category}</dd>
          <dt>Status</dt>
          <dd>{member.status_name || member.status}</dd>
          <dt>Phone</dt>
          <dd>{member.phone || "—"}</dd>
          <dt>Current membership</dt>
          <dd>
            {subscription && isMember ? (
              `${subscription.plan.name}, until ${formatDate(subscription.ends_at)}`
            ) : subscription ? (
              <>
                {subscription.plan.name}, until {formatDate(subscription.ends_at)}, but your status
                is {(member.status_name || member.status).toLowerCase()}. Please contact the
                library.
              </>
            ) : (
              <>
                Expired. Free books stay open to you.{" "}
                <Link href="/plans">Renew or choose a free plan</Link>.
              </>
            )}
          </dd>
        </dl>
      ) : (
        <p>
          You are not a member yet. <Link href="/plans">Choose a membership plan</Link> to get a
          member number and borrow items.
        </p>
      )}
      <p>To correct your name or contact details, ask library staff.</p>

      <h2>Circulation</h2>
      <p>
        <Link href="/circulation">Scan a book or open My circulation</Link> to request a physical
        copy and follow your loans and fines.
      </p>
      <h3>Current loans</h3>
      {loans.active.length === 0 ? (
        <p>You have no items on loan.</p>
      ) : (
        <LoanTable loans={loans.active} label="Current loans" returned={false} />
      )}
      <h3>History</h3>
      {loans.history.length === 0 ? (
        <p>You have no past loans yet.</p>
      ) : (
        <LoanTable loans={loans.history} label="Loan history" returned />
      )}
    </>
  )
}

/** The signed-in member's own profile and circulation history (ILMDAS-35). */
export function MemberProfile() {
  const { user, loading: authLoading } = useAuth()
  const [profile, setProfile] = useState<MyProfile | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [sessionEnded, setSessionEnded] = useState(false)
  // Each load gets a number; only the latest one may update the page, so a slow
  // response for a previous account never shows over the current one.
  const latestLoad = useRef(0)
  const userId = user?.id ?? null

  const load = useCallback(async () => {
    const thisLoad = ++latestLoad.current
    setProfile(null)
    setError(null)
    setSessionEnded(false)
    try {
      const loaded = await fetchMyProfile()
      if (thisLoad === latestLoad.current) setProfile(loaded)
    } catch (caught) {
      if (thisLoad !== latestLoad.current) return
      if (caught instanceof ApiRequestError && caught.status === 401) {
        setSessionEnded(true)
      } else {
        setError(errorMessage(caught, "Could not load your profile."))
      }
    }
  }, [])

  useEffect(() => {
    if (authLoading) return
    if (userId !== null) {
      void load()
    } else {
      latestLoad.current += 1
      setProfile(null)
      setError(null)
      setSessionEnded(false)
    }
    return () => {
      // Drop any response still in flight for this account.
      latestLoad.current += 1
    }
  }, [authLoading, userId, load])

  return (
    <section className="simple-page">
      <h1>My profile</h1>

      {authLoading ? <p>Loading…</p> : null}

      {!authLoading && !user ? (
        <p>
          <Link href="/login?next=/account">Sign in</Link> to see your profile and loans.
        </p>
      ) : null}

      {user && sessionEnded ? (
        <p role="alert">
          Your session has ended. <Link href="/login?next=/account">Sign in</Link> again.
        </p>
      ) : null}

      {user && error ? (
        <div role="alert">
          <p>{error}</p>
          <button type="button" onClick={() => void load()}>
            Try again
          </button>
        </div>
      ) : null}

      {user && !profile && !error && !sessionEnded ? <p>Loading your profile…</p> : null}

      {user && profile ? <ProfileDetails profile={profile} /> : null}
    </section>
  )
}
