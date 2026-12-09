import { CatalogueBrowser } from "@/components/CatalogueBrowser"
import { parseCatalogueFilters } from "@/lib/publicCatalogue"

type ArchivePageProps = {
  searchParams: Promise<Record<string, string | string[] | undefined>>
}

/**
 * The public Digital Archive: manuscripts, maps and photographs, shown with the same
 * cards and filters as the catalogue's Archives tab. Each item opens the scan viewer.
 */
export default async function ArchivePage({ searchParams }: ArchivePageProps) {
  const { filters, droppedCategory } = parseCatalogueFilters(await searchParams)
  return (
    <CatalogueBrowser
      filters={{ ...filters, format: "archives" }}
      droppedCategory={droppedCategory}
    />
  )
}
