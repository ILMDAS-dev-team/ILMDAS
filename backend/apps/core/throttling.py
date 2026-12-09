"""Request limits for public read-only content.

Public pages make a couple of anonymous calls each: the homepage payload that every
public page loads, then the page's own data such as the membership plans. The
site-wide anonymous limit of 100 a day would therefore block ordinary browsing, as it
did for the catalogue. Limit these per minute instead.
"""

from __future__ import annotations

from rest_framework.throttling import AnonRateThrottle, UserRateThrottle


class PublicContentAnonRateThrottle(AnonRateThrottle):
    scope = "public_content"


class PublicContentUserRateThrottle(UserRateThrottle):
    scope = "public_content_user"


PUBLIC_CONTENT_THROTTLES = [PublicContentAnonRateThrottle, PublicContentUserRateThrottle]
