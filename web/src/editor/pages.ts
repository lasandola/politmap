// Seitentexte und Schema des Editors, einmal pro Seitenaufruf (überstehen den Wechsel der Ansicht).
// Dieselben Objekte, die die Kataloge lesen: Änderungen hier erscheinen sofort auf der Seite
import type { ContentSchema } from '../content/rules'
import schemaJson from '../content/schema.json'
import about from '../content/seiten/about.json'
import data from '../content/seiten/data.json'
import home from '../content/seiten/home.json'
import method from '../content/seiten/method.json'
import nuggets from '../content/seiten/nuggets.json'
import strategy from '../content/seiten/strategy.json'
import workshop from '../content/seiten/workshop.json'
import type { Doc } from './model'
import { PageTexts } from './pageTexts'

export const schema = schemaJson as unknown as ContentSchema
export const pageTexts = new PageTexts(schema, { home, nuggets, workshop, about, strategy, method, data } as unknown as Record<string, Doc>)
