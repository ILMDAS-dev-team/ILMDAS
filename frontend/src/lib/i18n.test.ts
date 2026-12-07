import { isLanguageCode, LANGUAGE_CODES, translate } from "@/lib/i18n"

const RESET_KEYS = [
  "reset.title",
  "reset.note",
  "reset.emailLabel",
  "reset.emailPlaceholder",
  "reset.submit",
  "reset.sending",
  "reset.rememberPrompt",
  "reset.signIn",
  "reset.error.emptyEmail",
  "reset.error.generic",
  "reset.result.generic",
  "reset.result.noAccount",
  "reset.result.deliveryFailed",
  "reset.result.sent",
  "reset.result.queued",
  "resetConfirm.title",
  "resetConfirm.note",
  "resetConfirm.incompleteTitle",
  "resetConfirm.requestNew",
  "resetConfirm.newPasswordLabel",
  "resetConfirm.confirmPasswordLabel",
  "resetConfirm.submit",
  "resetConfirm.saving",
  "resetConfirm.successTitle",
  "resetConfirm.successBody",
  "resetConfirm.error.newPasswordRequired",
  "resetConfirm.error.confirmRequired",
  "resetConfirm.error.mismatch",
  "resetConfirm.error.generic",
  "resetConfirm.rememberPrompt",
  "resetConfirm.signIn",
]

test("all ILMDAS languages have the core navigation labels", () => {
  for (const language of LANGUAGE_CODES) {
    expect(translate(language, "nav.home")).not.toBe("")
    expect(translate(language, "hero.title")).not.toBe("")
    expect(translate(language, "nav.home")).not.toBe("nav.home")
    expect(translate(language, "card.readMore")).not.toBe("card.readMore")
    expect(translate(language, "nav.backToTop")).not.toBe("nav.backToTop")
    expect(translate(language, "nav.ebooks")).not.toBe("nav.ebooks")
    expect(translate(language, "nav.catalogue")).not.toBe("nav.catalogue")
    expect(translate(language, "catalogue.searchLabel")).not.toBe("catalogue.searchLabel")
    expect(translate(language, "gallery.title")).not.toBe("gallery.title")
    expect(translate(language, "reset.title")).not.toBe("reset.title")
    expect(translate(language, "reset.emailLabel")).not.toBe("reset.emailLabel")
    expect(translate(language, "reset.result.noAccount")).not.toBe("reset.result.noAccount")
  }
})

test("every reset string is translated in every language", () => {
  for (const language of LANGUAGE_CODES) {
    for (const key of RESET_KEYS) {
      const value = translate(language, key)
      expect(value).not.toBe(key)
      expect(value).not.toBe("")
      if (language !== "en") {
        // A missing key would fall back to English; these strings are all distinct.
        expect(value).not.toBe(translate("en", key))
      }
    }
  }
})

test("unknown keys and codes fall back safely", () => {
  expect(translate("om", "missing.key")).toBe("missing.key")
  expect(isLanguageCode("om")).toBe(true)
  expect(isLanguageCode("zz")).toBe(false)
  expect(isLanguageCode(undefined)).toBe(false)
})
