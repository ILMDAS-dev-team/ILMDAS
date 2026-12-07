import { CatalogueBrowser } from "@/components/CatalogueBrowser"
import { parseCatalogueFilters } from "@/lib/publicCatalogue"

type CataloguePageProps = {
  searchParams: Promise<Record<string, string | string[] | undefined>>
}

export default async function CataloguePage({ searchParams }: CataloguePageProps) {
  const { filters, droppedCategory } = parseCatalogueFilters(await searchParams)
  return <CatalogueBrowser filters={filters} droppedCategory={droppedCategory} />
}
