// Werte beim Bau (Deploy); ohne sie bleibt die Besuchszählung aus (lib/analytics.ts)
interface ImportMetaEnv {
  readonly VITE_MATOMO_URL?: string
  readonly VITE_MATOMO_SITE_ID?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
