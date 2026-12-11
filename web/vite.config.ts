import { copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync } from 'node:fs'
import { dirname, isAbsolute, join, sep } from 'node:path'
import react from '@vitejs/plugin-react'
import { type Plugin, defineConfig } from 'vite'
import { LANGS, collectRoutes, writeSeoFiles } from './seo.ts'

// Jede Ansicht hat eine eigene Adresse (/de/nr/5216/, /de/nr/5216/votes/39015/). Für statisches Hosting legen wir
// pro bekannter Adresse eine Kopie von index.html ab; den Rest fängt .htaccess auf.
// Vollständiges Vorrendern (Text im HTML, Vorschaubilder) folgt in einem späteren Schritt.
function routeShells(): Plugin {
  return {
    name: 'route-shells',
    apply: 'build',
    closeBundle() {
      const dist = join(import.meta.dirname, 'dist')
      const shell = join(dist, 'index.html')
      if (!existsSync(shell)) return
      const { pages, votes } = collectRoutes(dist)
      const routes = new Set<string>()
      for (const lang of LANGS) for (const p of [...pages, ...votes]) routes.add(`${lang}/${p}`)
      for (const r of routes) {
        const target = join(dist, r, 'index.html')
        mkdirSync(dirname(target), { recursive: true })
        copyFileSync(shell, target)
      }
      copyFileSync(shell, join(dist, '404.html'))
      console.log(`route-shells: ${routes.size} Adressen`)
    },
  }
}

// Drittlizenzen (Supervision AZ3): Beim Build entsteht dist/third-party-licenses.txt mit Name, Version, Lizenz und
// Lizenztext jedes Pakets, das im Bundle steckt (Code und Schriften), dazu die Zeichen der Themenfelder
// (Lucide). Im Wurzelordner, nicht unter /assets/: Deploy liefert die Datei ohne Langzeit-Cache aus.
function thirdPartyLicenses(): Plugin {
  const licenseFile = (dir: string) => {
    const name = existsSync(dir) ? readdirSync(dir).find((f) => /^(licen[sc]e|copying)(\.|-|$)/i.test(f)) : undefined
    return name ? readFileSync(join(dir, name), 'utf-8').trim() : ''
  }
  return {
    name: 'third-party-licenses',
    apply: 'build',
    generateBundle(_, bundle) {
      // Nur was wirklich ausgeliefert wird: Module mit Code im Bundle und Dateien wie Schriften aus Paketen
      const marker = `${sep}node_modules${sep}`
      const dirs = new Map<string, string>()
      const add = (path: string) => {
        const p = isAbsolute(path) ? path : join(import.meta.dirname, path)
        const at = p.lastIndexOf(marker)
        if (at < 0) return
        const parts = p.slice(at + marker.length).split(sep)
        const name = parts[0].startsWith('@') ? `${parts[0]}/${parts[1]}` : parts[0]
        const root = p.slice(0, at + marker.length) + name.split('/').join(sep)
        dirs.set(name, root)
      }
      for (const file of Object.values(bundle)) {
        if (file.type === 'chunk') {
          for (const [id, info] of Object.entries(file.modules)) if (info.renderedLength > 0) add(id)
        } else {
          for (const name of file.originalFileNames ?? []) add(name)
        }
      }
      const blocks: string[] = []
      for (const [name, dir] of [...dirs].sort(([a], [b]) => a.localeCompare(b))) {
        const pkg = JSON.parse(readFileSync(join(dir, 'package.json'), 'utf-8'))
        const text = licenseFile(dir) || `Lizenz laut package.json: ${pkg.license ?? 'nicht angegeben'}`
        blocks.push(`== ${name} ${pkg.version} (${pkg.license ?? 'ohne Angabe'})\n${pkg.homepage ? `${pkg.homepage}\n` : ''}\n${text}`)
      }
      // Vite liefert eigenen Code mit (modulepreload-Polyfill, Ladehilfe für nachgeladene Seiten) aus virtuellen Modulen,
      // die der Filter oben nicht sieht (Supervision BB1). Nur die Lizenz von Vite selbst, ohne die gebündelten Pakete.
      const viteDir = join(import.meta.dirname, 'node_modules', 'vite')
      const vitePkg = JSON.parse(readFileSync(join(viteDir, 'package.json'), 'utf-8'))
      const viteCore = readFileSync(join(viteDir, 'LICENSE.md'), 'utf-8').split('# Licenses of bundled dependencies')[0].trim()
      blocks.push(`== vite ${vitePkg.version} (${vitePkg.license}), Ladehilfen im Bundle\n${vitePkg.homepage ?? ''}\n\n${viteCore}`)
      const lucide = licenseFile(join(import.meta.dirname, 'src', 'icons', 'topics'))
      blocks.push(`== Lucide, Zeichen der Themenfelder (ISC)\nhttps://lucide.dev\n\n${lucide}`)
      const head = [
        'Politmap: Lizenzen der verwendeten Software',
        '',
        'Diese Datei entsteht beim Bau der Website. Sie nennt jedes Paket, dessen Code, Stil oder Schrift',
        'mit der Website ausgeliefert wird, mit Version, Lizenz und Lizenztext.',
        '',
      ].join('\n')
      this.emitFile({ type: 'asset', fileName: 'third-party-licenses.txt', source: `${head}\n${blocks.join('\n\n')}\n` })
    },
  }
}

// robots.txt, sitemap.xml, sitemap-abstimmungen.xml und llms.txt aus den Indexdateien im Build (siehe seo.ts).
function seoFiles(): Plugin {
  return {
    name: 'seo-files',
    apply: 'build',
    closeBundle() {
      const dist = join(import.meta.dirname, 'dist')
      if (!existsSync(dist)) return
      const template = readFileSync(join(import.meta.dirname, 'seo', 'llms.md'), 'utf-8')
      const { pages, votes } = writeSeoFiles(dist, template)
      console.log(`seo-files: ${pages.length} Seiten, ${votes.length} Abstimmungen je Sprache in den Sitemaps`)
    },
  }
}

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), routeShells(), seoFiles(), thirdPartyLicenses()],
})
