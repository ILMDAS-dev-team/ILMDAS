"""Request limits for the public catalogue.

Browsing makes several requests a page (list, counts, access), so the site-wide
anonymous limit of 100 a day would block a visitor, or a whole meeting room behind one
address, within minutes. These limits are per minute instead.
"""

from __future__ import annotations

from rest_framework.throttling import AnonRateThrottle, UserRateThrottle


class CatalogueBrowseRateThrottle(AnonRateThrottle):
    scope = "catalogue_browse"


class CatalogueBrowseUserRateThrottle(UserRateThrottle):
    scope = "catalogue_browse_user"


CATALOGUE_THROTTLES = [CatalogueBrowseRateThrottle, CatalogueBrowseUserRateThrottle]


class CatalogueMediaRateThrottle(AnonRateThrottle):
    scope = "catalogue_media"


class CatalogueMediaUserRateThrottle(UserRateThrottle):
    scope = "catalogue_media_user"


# A player asks for a file in byte ranges, once per seek, so media has its own budget.
MEDIA_THROTTLES = [CatalogueMediaRateThrottle, CatalogueMediaUserRateThrottle]
