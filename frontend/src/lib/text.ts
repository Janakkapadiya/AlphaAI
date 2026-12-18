/** The model (gpt-oss) often uses narrow no-break spaces (U+202F) and
 *  non-breaking hyphens (U+2011). Geist draws U+202F almost zero-width, so
 *  "2 + 2 is 4" looked like "2+2 is4". Use ordinary spaces/hyphens instead. */
export function normalizeText(text: string) {
  return text.replace(/[\u202F\u2007\u00A0]/g, ' ').replace(/\u2011/g, '-')
}
