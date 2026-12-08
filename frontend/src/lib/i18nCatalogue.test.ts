import { translate } from "@/lib/i18n"
import { catalogueStrings } from "@/lib/i18nCatalogue"

test("every catalogue key exists in English, Afaan Oromoo and Amharic", () => {
  const english = Object.keys(catalogueStrings.en).sort()
  expect(Object.keys(catalogueStrings.om).sort()).toEqual(english)
  expect(Object.keys(catalogueStrings.am).sort()).toEqual(english)
})

test("translate reads the catalogue strings", () => {
  expect(translate("en", "catalogue.format.books")).toBe("Books")
  expect(translate("om", "catalogue.format.books")).toBe("Kitaabota")
  // Keys already in the main dictionary still come from there.
  expect(translate("en", "nav.catalogue")).toBe("Catalogue")
})
