import { listParts, useI18n } from '../i18n'

// Aufzählung von Fraktionskürzeln: jedes Kürzel ohne Umbruch («Mitte-EVP» bleibt ganz),
// der Text bleibt beim Kopieren unverändert.
export function NameList({ items }: { items: string[] }) {
  const { m } = useI18n()
  return (
    <>
      {listParts(items, m).map((p, i) =>
        p.type === 'element' ? (
          <span key={i} className="nowrap">
            {p.value}
          </span>
        ) : (
          p.value
        ),
      )}
    </>
  )
}
