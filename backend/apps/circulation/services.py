"""Circulation rules. Loans, renewals and reservations are added with their stories.

``member_loans`` is the single place other modules read a member's loans from, so the
member profile (ILMDAS-35) keeps working unchanged when the loan tables arrive.
"""

from __future__ import annotations

from typing import Any, TypedDict


class MemberLoans(TypedDict):
    active: list[dict[str, Any]]
    history: list[dict[str, Any]]


def member_loans(user: Any) -> MemberLoans:
    """The account's current loans and its returned loans, newest first.

    There are no loan records yet, so both lists are empty. When the loan model is
    added, filter by ``user`` here: callers must never pass another account.
    """
    return {"active": [], "history": []}
