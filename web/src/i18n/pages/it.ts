// Versione italiana delle pagine Metodo, Dati e Chi siamo. Bozza, da rileggere da una persona
// di madrelingua italiana (stessa forma di de.ts).
import type { PageMessages } from './de'
import { explainById, fill, localize } from '../../content'
import about from '../../content/seiten/about.json'
import data from '../../content/seiten/data.json'
import method from '../../content/seiten/method.json'
import strategy from '../../content/seiten/strategy.json'
import workshop from '../../content/seiten/workshop.json'

const methodHead = localize(method, 'it', 'method')
const dataHead = localize(data, 'it', 'data')

const pages: PageMessages = {
  common: {
    toc: 'In questa pagina',
    more: 'Più dettagli',
    less: 'Meno',
    draft: 'Versione provvisoria: questa traduzione sarà ancora riletta da una persona di madrelingua italiana. In caso di dubbio fa fede la versione tedesca.',
    examples: 'Esempi dal',
    exampleState: (session, provisional, stand) => `${session}, ${provisional ? 'provvisoria' : 'conclusa'}${stand ? `, ${stand}` : ''}.`,
    belowMinimum: (min) => `Sotto ${min} votazioni contate solo numeri, nessuna quota.`,
    of: (a, b) => `${a} su ${b}`,
    yes: 'sì',
    no: 'no',
    loading: 'Caricamento degli esempi …',
    noData: 'Non è stato possibile caricare gli esempi. Le regole qui sopra valgono comunque.',
  },

  method: {
    get seo() {
      return methodHead.seo
    },
    get kicker() {
      return methodHead.kicker
    },
    get title() {
      return methodHead.title
    },
    get intro() {
      return methodHead.intro
    },
    meta: (v) => `Regole versione ${v.rulesVersion} · Codice ${v.code} · [Dati e fonte](@data)`,
    stepsTitle: 'Passo dopo passo',
    steps: [
      { id: 'scope', title: 'Caricare.', text: 'Carichiamo tutte le votazioni di una Camera con il voto di ogni parlamentare.' },
      { id: 'filter', title: 'Selezionare.', text: 'Le votazioni quasi unanimi vengono escluse. Contano solo quelle contese.' },
      {
        id: 'position',
        title: 'Determinare la posizione.',
        text: 'Ogni gruppo si colloca dove ha votato la maggioranza dei suoi membri presenti.',
      },
      {
        id: 'axis',
        title: 'Ordinare.',
        text: 'Dal comportamento di voto risulta un ordine da sinistra a destra. Il gruppo che detiene i seggi centrali è il centro.',
      },
      {
        id: 'cross-camp',
        title: 'Classificare.',
        text: 'Una maggioranza è trasversale se dalla parte della maggioranza c’è almeno un gruppo a sinistra e uno a destra del centro.',
      },
      {
        id: 'patterns',
        title: 'Contare gli schemi.',
        text: 'Contiamo quali gruppi hanno formato insieme la maggioranza. Le composizioni più frequenti di una legislatura si chiamano schemi.',
      },
      {
        id: 'scale',
        title: 'Confrontare.',
        text: 'Accanto a ogni cifra chiave c’è la fascia delle sessioni precedenti concluse della stessa legislatura.',
      },
    ],

    scope: {
      get title() {
        return methodHead.sections.scope.title
      },
      lead: (v) =>
        fill(methodHead.sections.scope.lead, { minMembers: v.minMembersNR === v.minMembersSR ? v.minMembersNR : `${v.minMembersNR} (Consiglio nazionale) o ${v.minMembersSR} (Consiglio degli Stati)` }),
      more: {
        source:
          'La base sono i voti individuali di ogni votazione, tratti dal servizio web Open Data dei Servizi del Parlamento. Il gruppo di un parlamentare figura nei dati di ciascuna votazione.',
        small:
          'I gruppi più piccoli sono trattati come parlamentari senza gruppo (`group_position.min_members`). Altrimenti i voti di poche persone apparirebbero come quelli di un «gruppo».',
        excluded: (items, council, session) => `${session}, ${council}: riguarda ${items}.`,
        excludedItem: (abbr, members) => `${abbr} con ${members} ${members === 1 ? 'membro' : 'membri'}`,
        independents:
          'I parlamentari senza gruppo contano nel risultato di una votazione, ma mai in un’analisi per gruppo. I grafici li mostrano solo come numero di seggi.',
        names:
          'L’analisi non considera i singoli parlamentari e non mostra nomi tratti dagli elenchi di voto. I testi ufficiali, come l’oggetto di una votazione, anche di una mozione d’ordine, o il titolo di una proposta, sono ripresi senza modifiche; possono contenere nomi.',
        absent:
          '«Senza voto» significa: non ha partecipato, scusato oppure presente senza votare. Di regola la presidente o il presidente della Camera non vota.',
      },
    },

    outcome: {
      get title() {
        return methodHead.sections.outcome.title
      },
      lead: (v) => fill(methodHead.sections.outcome.lead, { quorumNR: v.quorumNR, quorumSR: v.quorumSR }),
      more: [
        'L’interfaccia non fornisce un campo «accolto» o «respinto», solo il numero di voti. Determiniamo quindi noi il risultato secondo queste regole.',
        'Riconosciamo la maggioranza qualificata dall’oggetto della votazione, per esempio «freno alle spese» o «clausola d’urgenza», in tedesco, francese e italiano (`outcome.qualified_patterns`).',
        'Se il conteggio dà tanti sì quanti no, il risultato non è univoco nei dati. La votazione viene allora esclusa dall’analisi.',
      ],
    },

    filter: {
      get title() {
        return methodHead.sections.filter.title
      },
      lead: (v) => fill(methodHead.sections.filter.lead, { minMinority: v.minMinority, minVotes: v.minVotes }),
      live: (council, session, counted, votes) => `${session}, ${council}: ${counted} votazioni contate su ${votes}.`,
      more: {
        share: 'Conta la quota della parte minoritaria sui sì più i no. Le astensioni non contano (`filter.min_minority_share`).',
        example: (a, aCounts, b, bCounts) =>
          `Esempio: con 170 sì e 15 no la parte minoritaria ha il ${a}, la votazione ${aCounts ? 'conta' : 'è esclusa'}. Con 150 sì e 30 no ha il ${b}, la votazione ${bCounts ? 'conta' : 'è esclusa'}.`,
        minimum: (v) =>
          `Il minimo di ${v.minVotes} vale per ogni estratto separatamente: sessione, legislatura, tema, ogni tipo di votazione e ogni variante della forbice (\`filter.min_counted_votes\`). Sotto questa soglia il sito mostra solo numeri, non quote.`,
      },
    },

    position: {
      get title() {
        return methodHead.sections.position.title
      },
      lead: (v) =>
        fill(methodHead.sections.position.lead, { sideShare: v.sideShareHalf ? 'la metà' : `il ${v.sideShare}`, narrowBelow: v.narrowBelow }),
      vizLabel: 'Tre esempi di calcolo per la posizione di un gruppo',
      options: { yes: 'Sì', no: 'No', abstain: 'Astensione' },
      counts: (yes, no) => `${yes} sì, ${no} no`,
      result: {
        clear: (option) => option,
        narrow: (option, share) => `${option}, di misura (${share})`,
        split: 'diviso, nessuno schieramento',
      },
      more: {
        present: (half) =>
          `Contano tutti i membri presenti, astensioni comprese (\`group_position.min_share_for_side\`).${
            half ? ' Basta esattamente la metà, purché nessun’altra opzione abbia gli stessi voti.' : ''
          }`,
        tie: 'Se le due opzioni più forti hanno gli stessi voti, il gruppo è diviso.',
        noSide: 'I gruppi divisi e quelli che si astengono in maggioranza non stanno in nessuno schieramento.',
        narrow: '«Di misura» è solo un’indicazione (`group_position.narrow_below`). Non cambia alcuna cifra.',
      },
    },

    axis: {
      get title() {
        return methodHead.sections.axis.title
      },
      get lead() {
        return methodHead.sections.axis.lead
      },
      vizLabel: (council) => `Asse calcolato in ${council}, da sinistra a destra`,
      center: 'Centro',
      left: 'sinistra',
      right: 'destra',
      basis: (sessions) => `Base: ${sessions}.`,
      more: {
        pairs:
          'Per ogni coppia di gruppi contiamo quante volte entrambi hanno avuto la stessa posizione. Contano solo le votazioni contese in cui nessuno dei due era diviso.',
        mds: 'Un ridimensionamento multidimensionale classico sulla distanza 1 − concordanza dà l’asse (`axis.method`).',
        explained: (council, share) =>
          `In ${council} la prima dimensione spiega il ${share} delle differenze. Se questa quota è bassa, un solo asse non basta.`,
        direction: (v) =>
          `Il verso è una convenzione: il gruppo ${v.positiveGroup} sta a destra (\`axis.positive_group\`). Non è un giudizio.`,
        bootstrap: (v) => `Verifichiamo la solidità di ordine e centro con ${v.bootstrap} campioni tratti dalle votazioni (bootstrap).`,
        centerShare: (council, center, share) => `In ${council}, ${center} è il centro nel ${share} dei campioni.`,
        swap: (a, b, share) => `${a} e ${b} si scambiano il posto nel ${share} dei campioni.`,
        seats: 'I seggi provengono dall’ultima sessione della base. Altrimenti i subentranti conterebbero in aggiunta a chi ha lasciato.',
        display: (order) =>
          `In tutti gli altri grafici i gruppi compaiono in un ordine fisso, uguale nelle due Camere: ${order}. Quest’ordine è una scelta redazionale, perché ogni gruppo si trovi nello stesso punto in ogni grafico (\`display.group_order\`). Non deriva dai dati e non esprime alcuna posizione sull’asse. Solo l’asse calcolato determina se una maggioranza è trasversale.`,
        differs: (council, order) => `Ordine calcolato in ${council}: ${order}.`,
      },
    },

    crossCamp: {
      get title() {
        return methodHead.sections.crossCamp.title
      },
      get lead() {
        return methodHead.sections.crossCamp.lead
      },
      scheme: { left: 'A sinistra del centro', center: 'Centro', right: 'A destra del centro' },
      schemeLabel: (council) => `Schieramenti in ${council}`,
      examplesTitle: (council, session) => `Le maggioranze più frequenti in ${council}, ${session}`,
      columns: { majority: 'Maggioranza', against: 'contro', cross: 'Trasversale', votes: 'Numero' },
      none: 'nessuno',
      outside: 'La posizione sull’asse deriva dal comportamento di voto nella base, non da una classificazione esterna.',
      more: {
        altIntro: (council, session) => `Ecco la cifra chiave con altre definizioni (${council}, ${session}):`,
        columns: { definition: 'Definizione', cross: 'Trasversale' },
        defs: {
          main: 'Il centro da solo non forma uno schieramento',
          center_counts_right: 'Il centro conta a destra',
          center_counts_left: 'Il centro conta a sinistra',
          center_both_sides: 'Il centro conta da entrambe le parti',
          broad: (share, groups) => `Centro ampio, ${share} dell’estensione (${groups})`,
        },
        why: 'La definizione in vigore tratta allo stesso modo i due lati. Se il centro conta da un lato, la cifra dipende dal lato scelto. Se conta da entrambi, quasi ogni maggioranza sarebbe trasversale, perché il centro è quasi sempre nella maggioranza. Il centro ampio dipende molto dall’ampiezza scelta.',
        broad: 'Centro ampio significa: tutti i gruppi vicini al punto medio dell’asse ponderato per seggi formano insieme il centro. La vicinanza è una quota dell’estensione totale (`camps.broad_center_shares`).',
        noSide: 'I gruppi divisi o che si astengono non stanno in nessuno schieramento. Una votazione in parità viene esclusa.',
      },
    },

    patterns: {
      get title() {
        return methodHead.sections.patterns.title
      },
      lead: (v) => fill(methodHead.sections.patterns.lead, { patternCount: v.patternCount ?? '' }),
      examplesTitle: (council, session) => `Schemi al ${council}, ${session}`,
      columns: { majority: 'Maggioranza', others: 'Non nella maggioranza', cross: 'Trasversale', count: 'Numero', share: 'Quota' },
      none: 'nessuno',
      note: (legislature, other, combinations, covered, counted) =>
        `${legislature ? `Schemi della ${legislature}a legislatura. ` : ''}Altre: ${other === 1 ? '1 votazione' : `${other} votazioni`} in ${
          combinations === 1 ? '1 altra composizione' : `${combinations} altre composizioni`
        }. In tutto ${covered} delle ${counted} votazioni contate seguono gli schemi.`,
      more: {
        glyph:
          'Nel segno di uno schema ogni gruppo ha una propria colonna, nell’ordine fisso dei gruppi. In alto sono pieni i gruppi della maggioranza, in basso tutti gli altri. Gli schemi sono designati solo dai loro gruppi, senza etichette come «borghese» o «centro-sinistra».',
        rank: 'Quali composizioni sono schemi, e in quale ordine, lo determina l’intera legislatura (`patterns.count`). In caso di parità decide l’ordine fisso dei gruppi. Finché la legislatura è in corso, gli schemi possono cambiare a ogni sessione. Ciò figura allora nel rapporto delle modifiche ([Quando le cifre cambiano](#revisions)).',
        type: 'Come per ogni votazione, è l’asse della legislatura a determinare se uno schema è trasversale ([Trasversale](#cross-camp)).',
        others: (v) =>
          `Le votazioni con un’altra composizione contano come «altre». La copertura indica quale quota delle votazioni contate segue uno degli schemi. Sotto ${v.minVotes} votazioni contate ci sono solo numeri.`,
        headline: (v) =>
          `Il titolo del bilancio nomina lo schema più frequente della sessione con il suo numero. Il secondo è menzionato se si trova ${v.closePoints ? `al massimo ${v.closePoints} punti percentuali delle votazioni contate dietro il primo` : 'di poco dietro il primo'} (\`patterns.close_within\`). Se sono ugualmente frequenti, il titolo li nomina entrambi. Se un’altra composizione è stata frequente almeno quanto il primo schema, indica solo quale degli schemi è stato il più frequente.`,
        business:
          'Sopra gli oggetti, il bilancio nomina l’oggetto con più votazioni contate. Un singolo oggetto con molte votazioni, per esempio il preventivo, può costituire gran parte di uno schema. Per questo calcoliamo le quote anche facendo contare ogni oggetto allo stesso modo ([Nessuna ponderazione](#vote-types)).',
      },
    },

    scale: {
      get title() {
        return methodHead.sections.scale.title
      },
      get lead() {
        return methodHead.sections.scale.lead
      },
      examplesTitle: (council, session) => `Termine di confronto al ${council}, ${session}`,
      columns: { metric: 'Cifra chiave', value: 'Valore', band: 'Fascia', position: 'Collocazione' },
      rows: { cross: 'Trasversale', coverage: 'Copertura degli schemi' },
      range: (min, max) => `da ${min} a ${max}`,
      position: { within: 'nella fascia', above: 'più alto', below: 'più basso' },
      provisional: (position) => `finora ${position}`,
      basis: (sessions, previous) =>
        previous
          ? `Fascia ricavata da ${sessions === 1 ? '1 sessione' : `${sessions} sessioni`} della legislatura precedente.`
          : `Fascia ricavata da ${sessions === 1 ? '1 sessione precedente conclusa' : `${sessions} sessioni precedenti concluse`} di questa legislatura.`,
      running: 'La sessione è in corso, la collocazione è provvisoria.',
      none: 'Per questa sessione non c’è una fascia.',
      more: {
        basis: (v) =>
          `Una sessione è conclusa quando i suoi dati sono stati scaricati dopo l’ultimo giorno di sessione. Nella fascia entrano solo le sessioni concluse prima di quella considerata e con almeno ${v.minVotes} votazioni contate (\`scale.only_earlier\`). Contano anche le sessioni speciali (\`scale.session_types\`). Così la frase su una sessione precedente resta uguale quando se ne aggiungono di nuove.`,
        minimum: (v) =>
          `${v.scaleMinSessions ? `Servono almeno ${v.scaleMinSessions} sessioni di questo tipo` : 'Serve un numero minimo di sessioni di questo tipo'} (\`scale.min_sessions\`). Altrimenti vale la fascia della legislatura precedente, e la frase lo dice. Se anche lì sono troppo poche, non ci sono né fascia né collocazione. All’inizio di una legislatura la fascia manca quindi finché la legislatura precedente non è valutata.`,
        rounding: (v) =>
          `Valore e fascia sono ${v.scaleWhole ? 'arrotondati al punto percentuale intero' : 'arrotondati'}, come li mostra la pagina, e la collocazione si basa su questi valori arrotondati (\`scale.digits\`). Se il valore coincide con il più basso o con il più alto, rientra nella fascia.`,
        provisional: 'Durante una sessione la collocazione è provvisoria. La frase dice allora «finora» (`scale.position_while_provisional`).',
        below: (v) => `Sotto ${v.minVotes} votazioni contate non ci sono né fascia né collocazione, solo numeri.`,
        legislature: 'Per un’intera legislatura, al posto della fascia figura l’ampiezza di tutte le sue sessioni concluse, senza collocazione.',
        meaning: 'La fascia mostra solo che cosa è successo nelle sessioni precedenti. «Più alto» o «più basso» non significa migliore o peggiore, e la fascia non è una previsione.',
      },
    },

    voteTypes: {
      get title() {
        return methodHead.sections.voteTypes.title
      },
      get lead() {
        return methodHead.sections.voteTypes.lead
      },
      columns: { type: 'Tipo', votes: 'Contate', cross: 'Trasversali', share: 'Quota' },
      tooFew: 'troppo poche',
      businessTypes: { 'Mo.': 'mozione', 'Po.': 'postulato', 'Pet.': 'petizione', 'Kt.Iv.': 'iniziativa cantonale' },
      more: {
        types: (types, rest, byType = null) =>
          `Riconosciamo i tipi dall’oggetto della votazione (\`vote_types\`): ${types}.${byType ? ` Se nessuno corrisponde, decide il tipo dell’oggetto parlamentare (\`vote_types_by_business_type\`): ${byType}.` : ''} Tutto il resto vale come ${rest}.`,
        byBusinessTypeItem: (type, businessTypes) => `${type} per ${businessTypes}`,
        minimum: (v) => `Il tipo serve solo alla ripartizione. Anche qui vale il minimo di ${v.minVotes}.`,
        perBusiness: (v) =>
          `Per controllo calcoliamo la cifra chiave e le quote degli schemi anche facendo contare ogni oggetto allo stesso modo, indipendentemente dal numero di votazioni. Una quota è indicata solo a partire da ${v.minBusinesses} oggetti (\`filter.min_businesses\`); le votazioni senza oggetto non contano.`,
        perBusinessLive: (council, businesses, share) =>
          `In ${council}: ${businesses} oggetti${share ? `, di cui il ${share} trasversali` : ', troppo pochi per una quota'}.`,
      },
    },

    topics: {
      get title() {
        return methodHead.sections.topics.title
      },
      lead: (fields) => fill(methodHead.sections.topics.lead, { fields: fields == null ? '' : String(fields) }),
      more: {
        table: (version) =>
          `L’attribuzione si trova in \`config/topics.yaml\`${version ? `, versione ${version}` : ''}. Ogni settore ufficiale appartiene a un solo ambito tematico. Non stabiliamo un tema principale: tutti gli ambiti tematici di un oggetto valgono allo stesso modo. L’attribuzione è stata verificata e confermata. Se cambia, la versione aumenta.`,
        counts:
          'Per ambito tematico esistono per ora solo numeri: quanti oggetti e quante votazioni contate ne fanno parte, senza una cifra chiave propria. Un singolo oggetto con molte votazioni, come il preventivo, può costituire quasi da solo un ambito. Poiché un oggetto può avere più ambiti, la somma su tutti gli ambiti può superare il totale. Le votazioni senza oggetto non appartengono ad alcun ambito.',
        filter: 'Il filtro tematico mostra solo le votazioni di un ambito tematico o le evidenzia. Non cambia alcuna cifra chiave.',
      },
    },

    sensitivity: {
      get title() {
        return methodHead.sections.sensitivity.title
      },
      get lead() {
        return methodHead.sections.sensitivity.lead
      },
      vizLabel: 'Cifra chiave con altre soglie e definizioni',
      groups: {
        filter: 'Filtro delle votazioni quasi unanimi',
        side: 'Soglia per la posizione di un gruppo',
        center: 'Definizione del centro',
      },
      current: 'in vigore',
      votes: (n) => `${n} vot.`,
      more: {
        same: 'Asse e centro restano uguali in queste varianti (`filter.sensitivity_shares`, `group_position.side_share_sensitivity`, `camps.broad_center_shares`).',
        minimum: (v) => `Le varianti con meno di ${v.minVotes} votazioni compaiono senza quota, solo con il numero.`,
      },
    },

    cohesion: {
      get title() {
        return methodHead.sections.cohesion.title
      },
      get lead() {
        return methodHead.sections.cohesion.lead
      },
      more: {
        classes:
          'Senza voti divergenti significa: tutti i membri presenti hanno scelto la stessa opzione. Con divergenze significa: il gruppo ha una posizione, ma alcuni membri hanno scelto diversamente; un’astensione con posizione sì o no conta come divergenza. Se la posizione del gruppo è l’astensione, «senza voti divergenti» vale solo se tutti i presenti si sono astenuti. Diviso significa: nessuna posizione. Le votazioni in cui nessun membro ha votato sono contate a parte.',
        index:
          'Nel dettaglio di una votazione indichiamo anche l’indice di accordo (Agreement Index) di Hix, Noury e Roland (2005). Va da 0 (voti ripartiti in modo uguale tra sì, no e astensione) a 1 (tutti hanno votato allo stesso modo). Si contano i membri presenti di un gruppo con sì (S), no (N) e astensione (A):',
        letters: { yes: 'S', no: 'N', abstain: 'A' },
        formulaLabel: 'Indice di accordo: il gruppo più grande meno la metà degli altri voti, diviso per tutti i voti',
        example: (top, total, rest, half, result) =>
          `Esempio: 20 sì, 4 no, 1 astensione. Il gruppo più grande ha ${top} voti su ${total}, gli altri ${rest} contano per metà contro: (${top} − ${half}) / ${total} = ${result}.`,
      },
    },

    combinations: {
      get title() {
        return methodHead.sections.combinations.title
      },
      get lead() {
        return methodHead.sections.combinations.lead
      },
      more: {
        example: (types, constellation) =>
          constellation
            ? `La votazione esempio è la più recente ${types} nella costellazione più frequente: stessa maggioranza, stessa minoranza e stessi gruppi senza schieramento (\`example_vote\`).`
            : `La votazione esempio è la più recente ${types} con la maggioranza più frequente (\`example_vote\`).`,
        tie: 'Se due costellazioni sono ugualmente frequenti, vale quella con la votazione più recente.',
        fallback: 'Se non esiste una votazione di questi tipi, prendiamo la votazione più recente di ogni tipo.',
        together:
          '«Insieme nella maggioranza» significa: tutti i gruppi scelti stavano dalla parte della maggioranza. Anche altri gruppi possono averne fatto parte.',
        seats: 'I seggi provengono dall’ultima sessione dell’estratto.',
        counts: (v) => `In entrambi i casi si tratta di numeri. Compaiono quindi anche sotto il minimo di ${v.minVotes} votazioni.`,
        or: 'o',
      },
    },

    revisions: {
      get title() {
        return methodHead.sections.revisions.title
      },
      get lead() {
        return methodHead.sections.revisions.lead
      },
      more: [
        'Ogni bilancio indica le sessioni su cui si basa il suo asse.',
        'Quando una legislatura viene ricalcolata, confrontiamo la classificazione di ogni votazione con l’ultimo stato pubblicato. Le modifiche figurano in un file a sé (`aenderungen.json`) nel download della legislatura e nella nota di pubblicazione, anche quando cambiano gli schemi o il loro ordine.',
        'Una legislatura è conclusa quando è iniziata la successiva e ognuna delle sue sessioni è stata scaricata dopo la fine.',
        'Ogni bilancio porta la versione delle regole e lo stato del codice con cui è stato calcolato. Quando una regola cambia, la sua versione aumenta.',
      ],
    },

    aiTexts: {
      get title() {
        return methodHead.sections.aiTexts.title
      },
      get lead() {
        return methodHead.sections.aiTexts.lead
      },
      more: {
        writer: (label, model) =>
          `Attualmente ${label} scrive i testi (identificativo \`${model}\`), tramite l’interfaccia del fornitore svizzero Infomaniak e sempre con le stesse istruzioni fisse.`,
        writerUnknown: 'Ogni testo indica quale modello l’ha scritto.',
        sources:
          'Le fonti sono il titolo ufficiale, la situazione iniziale e, per gli interventi, il testo depositato, la motivazione e il parere del Consiglio federale. Solo questi campi vengono trasmessi al modello. I resoconti dei dibattiti dell’ATS non ne fanno parte, perché descrivono come il Parlamento ha discusso e deciso. Politmap lo mostra a partire dalle votazioni.',
        quotes: (button) =>
          `Ogni affermazione si basa su una citazione letterale della fonte. Il codice verifica che ogni citazione vi si trovi e che ogni numero figuri in una citazione o nel titolo. «${button}» visualizza le citazioni.`,
        review: (chip) =>
          `Un secondo modello di un altro produttore verifica ogni frase tedesca rispetto alle sue citazioni. Se trova una contraddizione o un fatto senza fonte, il modello che scrive corregge la frase una volta. Se il rilievo rimane, il modello che scrive riscrive una volta questa parte del testo e il secondo modello verifica di nuovo. Se rimane ancora un rilievo, questa parte non viene pubblicata, per esempio la versione in lingua semplice; se riguarda la breve frase introduttiva, non viene pubblicato alcun testo. Il francese e l’italiano sono controllati da regole, per esempio perché indichino gli stessi numeri del tedesco. Nessuna persona verifica i testi prima della pubblicazione, per questo portano la dicitura «${chip}». Se una persona ha verificato una lingua, ciò figura con la data accanto al testo.`,
        style: 'Al centro c’è l’oggetto: nomi solo se pertinenti per l’oggetto. Nessun giudizio, nulla su come si è votato. Designazioni ufficiali invece di termini militanti.',
        languages:
          'I testi esistono in tedesco, francese e italiano. Sono scritti in tedesco e poi tradotti in francese e italiano con le designazioni ufficiali dei Servizi del Parlamento. Ogni testo IA indica modello, stato della verifica, fonte e data del download.',
        hand: (written, unreviewed, reviewed) =>
          `Se un testo è scritto da persone, porta la dicitura «${written}», senza modello. Se il testo tedesco è scritto da persone, un modello lo traduce in francese e in italiano. La traduzione porta allora la dicitura «${unreviewed}», con modello e data della traduzione, e dopo la verifica da parte di persone «${reviewed}».`,
      },
    },

    limits: {
      get title() {
        return methodHead.sections.limits.title
      },
      items: [
        'Politmap conta quali gruppi erano insieme nella maggioranza. La cifra non dice se un risultato è un buon compromesso.',
        'Quello che è successo nelle commissioni, nei gruppi e nei colloqui prima della votazione non è visibile.',
        'Un solo asse semplifica. Descrive il comportamento di voto nella Camera, non programmi di partito.',
        'I gruppi non sono partiti. Un gruppo può riunire più partiti, per esempio il gruppo del Centro con il PEV.',
        'Nessuna affermazione sui singoli parlamentari, nessuna previsione.',
      ],
    },

    references: {
      get title() {
        return methodHead.sections.references.title
      },
      items: (v) => [
        'Hix, Simon; Noury, Abdul; Roland, Gérard (2005): Power to the Parties: Cohesion and Competition in the European Parliament, 1979–2001. British Journal of Political Science 35 (2), 209–234.',
        `Regole: \`config/rules.yaml\`, versione ${v.rulesVersion}. Metodo in dettaglio: \`docs/methode.md\` (in tedesco). Il codice non è ancora pubblico.`,
        'Da dove vengono i dati e come sono verificati: [Dati](@data).',
      ],
    },
  },

  data: {
    get seo() {
      return dataHead.seo
    },
    get kicker() {
      return dataHead.kicker
    },
    get title() {
      return dataHead.title
    },
    get intro() {
      return dataHead.intro
    },
    tiles: {
      source: 'Fonte',
      asOf: 'Scaricato',
      evaluated: 'Analizzato',
      counted: 'Votazioni contate',
      countedValue: (nr, sr) =>
        [nr != null ? `${nr} in Consiglio nazionale` : null, sr != null ? `${sr} in Consiglio degli Stati` : null].filter(Boolean).join(', '),
      weekly: (weekday, time) => `Fuori sessione: ogni ${weekday} alle ${time}`,
    },

    source: {
      get title() {
        return dataHead.sections.source.title
      },
      get lead() {
        return dataHead.sections.source.lead
      },
      columns: { rule: 'Condizione', how: 'Come la rispettiamo' },
      rows: [
        ['Citare la fonte', 'A piè di ogni pagina e in ogni download (file QUELLE.txt)'],
        ['Non presentarsi come pubblicazione ufficiale', 'Avviso a piè di ogni pagina, nome e grafica propri'],
        ['Non modificare il contenuto dei dati', 'I dati grezzi sono conservati senza modifiche, ogni download come stato a sé. Le analisi sono separate.'],
        ['Indicare chiaramente la data del download', 'Momento del download per ogni bilancio, a piè di ogni pagina e in ogni download'],
      ],
      rights: 'I diritti sui contenuti restano ai Servizi del Parlamento. Le condizioni per esteso: [parlamento.ch, Open Data Web Services](https://www.parlament.ch/it/über-das-parlament/fatti-e-cifre/open-data-web-services).',
    },

    coverage: {
      get title() {
        return dataHead.sections.coverage.title
      },
      get lead() {
        return dataHead.sections.coverage.lead
      },
      evaluated: (council, sessions) => `Analizzato in ${council}: ${sessions}.`,
      timelineHint: 'Una casella è una sessione ordinaria. Piena: analizzata; tratteggiata: non ancora analizzata.',
      more: (srSince) => [
        `L’interfaccia non attribuisce le votazioni del Consiglio degli Stati ad alcuna sessione. Le attribuiamo tramite la data: una votazione appartiene a una sessione se cade tra il suo primo e il suo ultimo giorno. ${srSince != null ? `Dal ${srSince} ogni` : 'Ogni'} votazione del Consiglio degli Stati cade in esattamente una sessione.`,
        'Se un seggio è vacante, ci sono meno voti individuali che seggi. La verifica avviene quindi rispetto al risultato dell’interfaccia, non al numero di seggi.',
        'Per alcune votazioni l’interfaccia non fornisce un oggetto con numero. Contano come tutte le altre, ma compaiono senza link a Curia Vista.',
      ],
    },

    pipeline: {
      get title() {
        return dataHead.sections.pipeline.title
      },
      get lead() {
        return dataHead.sections.pipeline.lead
      },
      schemeLabel: 'Procedura dall’interfaccia al sito',
      steps: [
        { id: 'fetch', title: 'Download', sub: 'da ws.parl.ch' },
        { id: 'raw', title: 'Dati grezzi', sub: 'senza modifiche, con l’ora' },
        { id: 'tables', title: 'Tabelle', sub: 'gruppo, oggetto, votazione, voto' },
        { id: 'metrics', title: 'Cifre chiave', sub: 'secondo le regole' },
        { id: 'check', title: 'Rapporto di verifica', sub: 'secondo calcolo indipendente' },
        { id: 'site', title: 'Sito', sub: 'file da visualizzare e scaricare' },
      ],
      more: {
        loaded: 'Si caricano le sessioni, le votazioni delle due Camere con i voti individuali, gli oggetti e i loro settori.',
        codesIntro: 'Ecco come contano i codici di voto dell’interfaccia:',
        columns: { code: 'Codice', meaning: 'Significato', counts: 'Conta come' },
        codes: [
          ['+', 'Sì', 'Sì'],
          ['−', 'No', 'No'],
          ['=', 'Astensione', 'Astensione'],
          ['0', 'non ha partecipato', 'senza voto'],
          ['E', 'scusato', 'senza voto'],
          ['X', 'presente, senza votare (raro, Consiglio degli Stati)', 'senza voto'],
          ['P', 'presidenza', 'non conta per alcun gruppo'],
        ],
        unknown: 'Un codice sconosciuto interrompe l’elaborazione, invece di contare in modo sbagliato in silenzio.',
        sums: (nr, sr) =>
          `Per ogni votazione i voti individuali devono corrispondere, codice per codice, al risultato indicato dall’interfaccia stessa. Non ci sono mai più voti individuali che seggi${nr != null && sr != null ? ` (${nr} o ${sr})` : ''}. Altrimenti l’elaborazione si interrompe e nulla viene pubblicato.`,
        final: 'Un bilancio è concluso solo se il download è avvenuto dopo l’ultimo giorno di sessione (ora di Zurigo). Prima è provvisorio.',
        checks:
          'Il secondo programma non condivide codice con l’analisi. Ricalcola dai dati grezzi la cifra chiave, la classificazione di ogni votazione e le posizioni dei gruppi, e verifica regole come «nessuna quota sotto il minimo» e «ogni citazione di un testo IA figura alla lettera nella fonte». Un errore blocca una pubblicazione automatica.',
      },
    },

    updates: {
      get title() {
        return dataHead.sections.updates.title
      },
      lead: (times, weekday, weeklyTime, checks = null) =>
        times && checks
          ? `Durante una sessione verifichiamo dalle ${checks.from} alle ${checks.until} (ora di Zurigo) ogni ${checks.interval} minuti se ci sono nuove votazioni, e scarichiamo i dati solo in quel caso. Se una seduta si prolunga, continuiamo finché arrivano nuove votazioni. Inoltre scarichiamo tutto ogni giorno alle ${times}, e un’ultima volta il giorno dopo la fine della sessione. Fuori sessione una volta alla settimana${
              weekday && weeklyTime ? `, il ${weekday} alle ${weeklyTime}` : ''
            }.`
          : times
          ? `Durante una sessione scarichiamo i dati ogni giorno alle ${times} (ora di Zurigo), e un’ultima volta il giorno dopo la fine della sessione. Fuori sessione una volta alla settimana${
              weekday && weeklyTime ? `, il ${weekday} alle ${weeklyTime}` : ''
            }.`
          : 'Durante una sessione scarichiamo i dati più volte al giorno, fuori sessione una volta alla settimana.',
      gate: 'Gli aggiornamenti automatici vanno online solo se il rapporto di verifica non mostra errori. Altrimenti resta online l’ultimo stato verificato. La riga della fonte a piè di ogni pagina indica quando sono stati scaricati i dati mostrati.',
      weekdays: ['lunedì', 'martedì', 'mercoledì', 'giovedì', 'venerdì', 'sabato', 'domenica'],
      why: 'I Servizi del Parlamento non segnalano da sé i nuovi dati. Per questo interroghiamo l’interfaccia regolarmente, a intervalli brevi durante le sedute e in più a orari fissi.',
    },

    downloads: {
      get title() {
        return dataHead.sections.downloads.title
      },
      get lead() {
        return dataHead.sections.downloads.lead
      },
      items: [
        'il bilancio in JSON, esattamente il file che legge il sito;',
        'i dati grezzi del download come archivio (`rohdaten.tar.gz`), senza modifiche, con un file QUELLE.txt (fonte, momento del download, avviso «non è una pubblicazione ufficiale»). Poiché non sono modificati, i dati grezzi contengono anche i nomi dei parlamentari, come li fornisce l’interfaccia. Politmap non li analizza.',
      ],
      legislature:
        'Per ogni legislatura si aggiunge un pacchetto: il bilancio della legislatura, i dati grezzi di tutte le sessioni, tutti i rapporti (sessioni e settori) e l’elenco delle classificazioni modificate (`aenderungen.json`).',
      later: 'Per questo stato non ci sono ancora download.',
      link: (session) => `Dati grezzi e bilancio, ${session}`,
      more: ['Codifica UTF-8, date e ore secondo ISO 8601, orari in UTC.', 'Struttura dei file JSON: contratto dei dati `web/src/data/types.ts`.'],
    },

    versions: {
      get title() {
        return dataHead.sections.versions.title
      },
      get lead() {
        return dataHead.sections.versions.lead
      },
      columns: { what: 'Che cosa', file: 'File', state: 'Stato' },
      rows: {
        rules: 'Regole (soglie, definizioni)',
        texts: 'Testi IA (modelli, verifiche)',
        prompts: 'Richieste al modello',
        schedule: 'Calendario dei download',
        code: 'Codice',
        snapshot: 'Dati grezzi',
        topics: 'Ambiti tematici (attribuzione dei settori)',
      },
      files: { code: 'Commit Git', snapshot: 'Momento del download (UTC)', prompts: '`config/prompts/`' },
      after: 'Quando una regola cambia, la sua versione aumenta. Le cifre chiave dipendono solo dalle regole, dai dati grezzi e dal codice; i testi IA e il calendario non cambiano alcuna cifra, gli ambiti tematici solo i numeri per ambito. Per i testi IA sono indicate tutte le versioni con cui sono stati scritti i testi mostrati.',
    },

    license: {
      get title() {
        return dataHead.sections.license.title
      },
      items: [
        'Le analisi e i grafici di Politmap sono sotto licenza [Creative Commons Attribuzione 4.0 Internazionale (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/deed.it). Riutilizzo e modifica sono consentiti, anche a scopo commerciale, citando Politmap come fonte.',
        'Il codice è consultabile pubblicamente, affinché ogni cifra possa essere verificata. Tutti i diritti restano riservati: leggerlo ed eseguirlo per rifare i calcoli è consentito, copiarlo e riutilizzarlo no.',
        'I dati e i testi ufficiali dei Servizi del Parlamento non ne fanno parte. Per essi continuano a valere le loro condizioni, anche nei nostri download dei dati grezzi.',
        'I simboli degli ambiti tematici si basano su [Lucide](https://lucide.dev) (licenza ISC). I testi di licenza di tutti i componenti di terzi, cioè librerie software, caratteri e simboli, si trovano in un [file separato](/third-party-licenses.txt).',
      ],
      cite: (asOf, v) =>
        `Citare così: «Politmap, analisi di dati dei Servizi del Parlamento dell’Assemblea federale, Berna. Download ${asOf}, regole ${v}.»`,
    },

    contact: {
      get title() {
        return dataHead.sections.contact.title
      },
      get lead() {
        return dataHead.sections.contact.lead
      },
    },
  },

  foot: {
    details: 'Nel dettaglio',
    jump: (title) => `Alla sezione ${title}`,
  },

  dataBoard: {
    live: {
      label: 'Controllo di nuove votazioni',
      state: {
        active: (n) => `Attivo · ogni ${n} minuti`,
        grace: 'Proroga',
        paused: 'In pausa',
        delayed: 'In ritardo',
      },
      sub: {
        active: (until) => `fino alle ${until}, poi finché si vota`,
        grace: (until) => (until ? `per ora fino alle ${until}, più a lungo se si continua a votare` : 'finché si vota'),
        paused: (next) => (next ? `prossimo aggiornamento completo ${next}` : 'nessun aggiornamento completo previsto'),
        delayed: 'Un controllo non è avvenuto. I dati mostrati restano validi.',
      },
      lastCheck: 'Ultimo controllo',
      lastFull: 'Ultimo aggiornamento completo',
      none: 'ancora nessun segnale',
      time: (t) => t,
      dayTime: (day, t) => `${day}, ${t}`,
      nextCheck: (t) => `prossimo ${t}`,
      notAccepted: 'non avviato',
      nextFull: (when) => `prossimo ${when}`,
      today: 'oggi',
      tomorrow: 'domani',
      yesterday: 'ieri',
      date: (weekday, day) => `${weekday} ${day}`,
      wait: 'Lo stato attuale del controllo appare non appena la pagina è caricata nel browser.',
    },
    today: {
      title: 'Aggiornamenti oggi',
      sub: 'Quando scarichiamo i dati e se il controllo è in corso. Orari di Zurigo.',
      weekTitle: 'Aggiornamenti questa settimana',
      hint: {
        neutral: 'Ecco come si svolge un giorno di sessione.',
        session: 'Oggi è un giorno di sessione: aggiornamenti completi a orari fissi e, nel frattempo, controllo di nuove votazioni.',
        closing: 'La sessione è terminata ieri. Oggi ci sono solo gli aggiornamenti completi, senza controllo nel frattempo.',
        closingGrace: (until) =>
          `La sessione è terminata ieri, la proroga dura ancora${until ? ` fino alle ${until}` : ''}. Poi oggi ci saranno solo gli aggiornamenti completi.`,
        closingDone: (next) => `La sessione è terminata ieri, gli aggiornamenti completi di oggi sono passati. Il prossimo è previsto ${next}.`,
        night: (until) => `La proroga di ieri dura ancora${until ? ` fino alle ${until}` : ''}. Poi oggi comincia un nuovo giorno di sessione.`,
        week: (next) => `Fino alla prossima sessione basta un aggiornamento completo alla settimana. Il prossimo è previsto ${next}.`,
        sample: 'Oggi non è un giorno di sessione. Ecco come si svolge un giorno di sessione.',
      },
      at: {
        today: (time) => `oggi alle ${time}`,
        day: (weekday, day, time) => `${weekday} ${day} alle ${time}`,
      },
      aria: (times, n, from, until) =>
        `Aggiornamenti in un giorno di sessione: aggiornamenti completi alle ${times}, nel frattempo controllo ogni ${n} minuti dalle ${from} alle ${until}, poi proroga finché si vota.`,
      ariaClosing: (times) => `Giorno dopo la fine della sessione: aggiornamenti completi alle ${times}, senza controllo nel frattempo.`,
      ariaWeek: (from, to) => `Aggiornamenti completi previsti da ${from} a ${to}.`,
      ariaWeekly: (at) => `Aggiornamento settimanale ${at}.`,
      ariaDays: (days, times) => `Giorni di sessione ${days}: aggiornamenti alle ${times}, controllo nel frattempo.`,
      ariaAfter: (day, times) => `Giorno dopo la fine della sessione, ${day}: aggiornamenti alle ${times}.`,
      ariaNext: (at) => `Prossimo aggiornamento completo ${at}.`,
      now: (t) => `ora ${t}`,
      next: (t) => `prossimo ${t}`,
      legend: {
        full: 'Aggiornamento completo: scaricare, calcolare, verificare, pubblicare',
        check: 'Controllo: ci sono nuove votazioni?',
        small: (times) => `Aggiornamento completo alle ${times}`,
        sessionDay: 'Giorno di sessione',
        window: (from, until) => `Finestra di controllo ${from}–${until}`,
        grace: 'Proroga, finché la Camera vota ancora',
      },
      cards: {
        current: 'ora',
        active: { title: 'Attivo', line: (n) => `Controllo ogni ${n} minuti`, text: (from, until) => `Giorno di sessione, dalle ${from} alle ${until}` },
        grace: {
          title: 'Proroga',
          line: (until) => (until ? `Controllo fino alle ${until}` : 'Controllo finché si vota'),
          text: (until, minutes) => `Dopo le ${until}, finché l’ultima votazione risale a meno di ${minutes} minuti fa`,
        },
        paused: { title: 'In pausa', line: (next) => (next ? `Prossimo aggiornamento completo ${next}` : 'Nessun aggiornamento completo previsto'), text: 'Fuori sessione e di notte' },
        delayed: {
          title: 'In ritardo',
          line: (ago) => (ago ? `Ultimo controllo ${ago} fa` : 'Controllo mancante'),
          text: 'Un controllo non è avvenuto. I dati mostrati restano validi.',
        },
      },
      ago: (minutes) => (minutes < 60 ? `${minutes} minuti` : `${Math.floor(minutes / 60)} ore`),
      why: (n) =>
        `I Servizi del Parlamento non segnalano da sé i nuovi dati. Nei giorni di sessione verifichiamo quindi ogni ${n} minuti se ci sono nuove votazioni. Solo allora parte l’aggiornamento completo, e i numeri vengono pubblicati solo con il rapporto di verifica verde.`,
    },
    evaluated: {
      title: 'Che cosa è analizzato',
      sub: 'I dati stessi: fonte, sessione analizzata e quante votazioni contano.',
      sourceText: 'Servizio web Open Data ws.parl.ch. I dati grezzi restano invariati, ogni scaricamento è conservato a parte.',
      conditions: 'Condizioni dei Servizi del Parlamento',
      chips: ['Fonte indicata', 'Non ufficiale', 'Invariato', 'Ora di scaricamento indicata'],
      running: (end) => `La sessione dura fino al ${end}. Poi sarà conclusa.`,
      closed: (end) => `Tutti i giorni di seduta fino al ${end} sono analizzati.`,
      rules: (v) => `Regole ${v}`,
      downloads: 'Download',
      countedNote: (share) => `Contate: votazioni contese, la parte minore raggiunge almeno ${share}`,
      of: (total) => `su ${total} contate`,
      notCounted: (n) => `${n} non contate (quasi unanimi o parità di voti)`,
      lastVote: (t) => `ultima votazione ${t}`,
      fetched: (t) => `scaricato ${t}`,
      barLabel: (council, counted, total) => `${council}: ${counted} votazioni contate su ${total}`,
    },
    coverage: {
      ofSessions: (total) => `su ${total} sessioni`,
      special: (n) => (n === 1 ? 'più una sessione speciale' : `più ${n} sessioni speciali`),
      since: (session) => `analizzato dalla ${session}`,
      hint: (leg) => `Una casella è una sessione ordinaria della ${leg}a legislatura. Piena: analizzata, tratteggiata: deve ancora venire.`,
      gridLabel: (council, done, total) => `${council}: ${done} sessioni ordinarie analizzate su ${total}`,
    },
    pipelineNote: 'Gli aggiornamenti automatici vengono pubblicati solo se il rapporto di verifica non segnala errori. Altrimenti resta l’ultimo stato verificato.',
    rest: {
      title: 'Download, versioni, licenza',
      downloads: 'Download',
      downloadsText: 'Bilancio in JSON e dati grezzi per sessione, pacchetto per legislatura, sempre con QUELLE.txt',
      versions: 'Versioni',
      versionsText: (parts) => parts.join(' · '),
      rules: (v) => `Regole ${v}`,
      topics: (v) => `Ambiti ${v}`,
      schedule: (v) => `Calendario ${v}`,
      code: (v) => `Codice ${v}`,
      license: 'Licenza e citazione',
      licenseText: 'Analisi sotto CC BY 4.0, codice consultabile con diritti riservati, dati secondo le condizioni dei Servizi del Parlamento',
      errorTitle: 'Trovato un errore?',
      errorText: 'Segnalatecelo: indichiamo le correzioni.',
      errorLink: 'Segnalare un errore',
    },
    detailsTitle: 'Tutte le indicazioni nel dettaglio',
  },

  methodBoard: {
    stepsLabel: 'Passo dopo passo',
    threshold: 'Soglia',
    thresholdUnit: 'almeno per la parte minore',
    thresholdText: (min) => `Le votazioni quasi unanimi non dicono nulla su chi forma una maggioranza con chi. Mostriamo quote solo a partire da ${min} votazioni contate.`,
    countedOf: (total) => `su ${total} contate`,
    sessionCouncil: (session, council) => `${session}, ${council}`,
    position: {
      yes: 'Sì',
      narrow: (share) => `Sì, di misura (${share})`,
      split: 'diviso, nessuna parte',
      votes: (y, n) => `${y} sì, ${n} no`,
      note: (side, narrow) =>
        `L’opzione deve raccogliere almeno ${side} dei presenti.${narrow ? ` Sotto il ${narrow} indichiamo la posizione come di misura.` : ''}`,
      half: 'la metà',
      barLabel: (y, n, label) => `${y} sì, ${n} no: ${label}`,
    },
    axis: {
      note: (council, leg) => `${council}, ${leg}. Larghezza = seggi. Centro: il gruppo che occupa i seggi centrali (bordato).`,
      seats: (abbr, seats, center) => `${abbr}: ${seats} seggi${center ? ', centro dell’asse' : ''}`,
    },
    more: 'Di più sul metodo',
    detailsTitle: 'Le regole nel dettaglio',
  },

  aboutBoard: {
    notTitle: 'Che cosa Politmap non è',
    not: ['Singoli parlamentari', 'Classifiche', 'Previsioni', 'Aiuto al voto', 'Pubblicazione ufficiale'],
    notLabel: 'Che cosa Politmap non è',
    pilotChip: 'Pilota',
    groupTitle: 'Nome, lingue, chi c’è dietro',
    privacyText: 'Nessun dato richiesto, nessun cookie, niente di terzi.',
    privacyLink: 'Alla protezione dei dati',
    originTitle: 'Com’è nato',
    originEyebrow: 'Origine',
    originHeading: 'Politmap nasce come lavoro di diploma',
    originText: 'Politmap risale al lavoro di diploma «Politik für alle!» di Sario Haladjian, Interaction Design HF alla Schule für Gestaltung Zürich, 2024. Il lavoro pensava la politica come un insieme, in un solo luogo: elezioni, votazioni, firme per iniziative e referendum e ciò che accade in Parlamento. Politmap ne riprende una parte, chi forma maggioranze con chi in Parlamento, e il design system.',
    originLink: 'Al lavoro di diploma',
    newTab: '(si apre in una nuova scheda)',
    stepsLabel: 'Tappe di Politmap',
    done: 'raggiunto',
    upcoming: 'previsto',
    // Stationen: Jahreszahlen sind feste Tatsachen, keine Zahlen aus Regeln oder Daten (digits-allow.json)
    steps: [
      { when: '2024', title: 'Lavoro di diploma «Politik für alle!»', text: 'Interaction Design HF, Schule für Gestaltung Zürich. La politica come un insieme, in un solo luogo.', done: true },
      { when: 'Dicembre 2026', title: 'Pilota', text: 'Primo bilancio di sessione con dati reali, entrambe le Camere, secondo regole aperte.', done: true },
      { when: 'Autunno 2027', title: 'Bilancio di legislatura', text: 'Tutta la 52ª legislatura in un colpo d’occhio.', done: false },
    ],
  },

  strategyBoard: {
    toolsChip: 'In corso',
    contactTitle: 'Una domanda ai dati?',
    contactButton: 'Richiesta per e-mail',
  },

  privacy: {
    title: 'Nessun dato richiesto',
    facts: ['Nessun account', 'Nessun modulo', 'Nessun cookie', 'Niente di terzi', 'Server in Svizzera'],
    detailsTitle: 'Nel dettaglio',
  },
  strategy: localize(strategy, 'it', 'strategy'),
  about: localize(about, 'it', 'about'),
  // Werkstatt: drei kurze Erklärungen je Frage (content/seiten/workshop.json), nach id der Frage
  workshop: {
    labels: { what: 'Di che cosa si tratta', says: 'Che cosa mostra', use: 'A che cosa serve' },
    get explain() {
      return explainById(localize(workshop, 'it', 'workshop').items)
    },
  },
}

export default pages
