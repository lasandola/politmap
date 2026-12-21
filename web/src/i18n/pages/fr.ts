// Version française des pages Méthode, Données et À propos. Brouillon, à relire par une personne
// de langue maternelle française (même forme que de.ts).
import type { PageMessages } from './de'
import { explainById, fill, localize } from '../../content'
import about from '../../content/seiten/about.json'
import data from '../../content/seiten/data.json'
import method from '../../content/seiten/method.json'
import strategy from '../../content/seiten/strategy.json'
import workshop from '../../content/seiten/workshop.json'

const methodHead = localize(method, 'fr', 'method')
const dataHead = localize(data, 'fr', 'data')

const pages: PageMessages = {
  common: {
    toc: 'Sur cette page',
    more: 'En détail',
    less: 'Moins',
    draft: 'Version provisoire\u202f: cette traduction sera encore relue par une personne de langue maternelle française. En cas de doute, la version allemande fait foi.',
    examples: 'Exemples tirés du',
    exampleState: (session, provisional, stand) => `${session}, ${provisional ? 'provisoire' : 'terminée'}${stand ? `, ${stand}` : ''}.`,
    belowMinimum: (min) => `En dessous de ${min} votes comptés, seulement des nombres, pas de parts.`,
    of: (a, b) => `${a} sur ${b}`,
    yes: 'oui',
    no: 'non',
    loading: 'Chargement des exemples …',
    noData: 'Les exemples n’ont pas pu être chargés. Les règles ci-dessus restent valables.',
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
    meta: (v) => `Règles version ${v.rulesVersion} · Code ${v.code} · [Données et source](@data)`,
    stepsTitle: 'Étape par étape',
    steps: [
      { id: 'scope', title: 'Charger.', text: 'Nous chargeons tous les votes d’un conseil avec la voix de chaque parlementaire.' },
      { id: 'filter', title: 'Sélectionner.', text: 'Les votes presque unanimes sont écartés. Seuls les votes disputés comptent.' },
      {
        id: 'position',
        title: 'Déterminer la position.',
        text: 'Chaque groupe se place là où la majorité de ses membres présents a voté.',
      },
      {
        id: 'axis',
        title: 'Ordonner.',
        text: 'Le comportement de vote donne un ordre de gauche à droite. Le groupe qui détient les sièges du milieu forme le centre.',
      },
      {
        id: 'cross-camp',
        title: 'Classer.',
        text: 'Une majorité va au-delà des camps si le côté de la majorité compte au moins un groupe à gauche et un à droite du centre.',
      },
      {
        id: 'patterns',
        title: 'Compter les schémas.',
        text: 'Nous comptons quels groupes ont formé ensemble la majorité. Les compositions les plus fréquentes d’une législature sont appelées schémas.',
      },
      {
        id: 'scale',
        title: 'Comparer.',
        text: 'Chaque chiffre clé est accompagné de la bande des sessions précédentes terminées de la même législature.',
      },
    ],

    scope: {
      get title() {
        return methodHead.sections.scope.title
      },
      lead: (v) =>
        fill(methodHead.sections.scope.lead, { minMembers: v.minMembersNR === v.minMembersSR ? v.minMembersNR : `${v.minMembersNR} (Conseil national) ou ${v.minMembersSR} (Conseil des États)` }),
      more: {
        source:
          'La base, ce sont les voix individuelles de chaque vote, tirées du service web Open Data des Services du Parlement. Le groupe d’un ou d’une parlementaire figure dans les données de chaque vote.',
        small:
          'Nous traitons les groupes plus petits comme des parlementaires sans groupe (`group_position.min_members`). Sinon, les voix de quelques personnes apparaîtraient comme celles d’un «\u202fgroupe\u202f».',
        excluded: (items, council, session) => `${session}, ${council}\u202f: cela concerne ${items}.`,
        excludedItem: (abbr, members) => `${abbr} avec ${members} ${members === 1 ? 'membre' : 'membres'}`,
        independents:
          'Les parlementaires sans groupe comptent dans le résultat d’un vote, mais jamais dans une analyse par groupe. Les graphiques ne les montrent que comme nombre de sièges.',
        names:
          'L’analyse ne porte pas sur les parlementaires individuellement et ne montre aucun nom tiré des listes de vote. Les textes officiels, comme l’objet d’un vote, y compris d’une motion d’ordre, ou le titre d’une proposition, sont repris tels quels\u202f; ils peuvent contenir des noms.',
        absent:
          '«\u202fSans voix\u202f» signifie\u202f: n’a pas participé, excusé ou présent sans voter. La présidente ou le président du conseil ne vote en règle générale pas.',
      },
    },

    outcome: {
      get title() {
        return methodHead.sections.outcome.title
      },
      lead: (v) => fill(methodHead.sections.outcome.lead, { quorumNR: v.quorumNR, quorumSR: v.quorumSR }),
      more: [
        'L’interface ne fournit pas de champ «\u202faccepté\u202f» ou «\u202frejeté\u202f», seulement le nombre de voix. Nous déterminons donc le résultat nous-mêmes selon ces règles.',
        'Nous reconnaissons la majorité qualifiée à l’objet du vote, par exemple «\u202ffrein aux dépenses\u202f» ou «\u202fclause d’urgence\u202f», en allemand, en français et en italien (`outcome.qualified_patterns`).',
        'Si le décompte donne autant de oui que de non, le résultat n’est pas univoque dans les données. Le vote est alors écarté de l’analyse.',
      ],
    },

    filter: {
      get title() {
        return methodHead.sections.filter.title
      },
      lead: (v) => fill(methodHead.sections.filter.lead, { minMinority: v.minMinority, minVotes: v.minVotes }),
      live: (council, session, counted, votes) => `${session}, ${council}\u202f: ${counted} votes comptés sur ${votes}.`,
      more: {
        share: 'Ce qui compte, c’est la part du camp minoritaire dans les oui et les non. Les abstentions ne comptent pas (`filter.min_minority_share`).',
        example: (a, aCounts, b, bCounts) =>
          `Exemple\u202f: avec 170 oui et 15 non, le camp minoritaire obtient ${a}, le vote ${aCounts ? 'compte' : 'est écarté'}. Avec 150 oui et 30 non, il obtient ${b}, le vote ${bCounts ? 'compte' : 'est écarté'}.`,
        minimum: (v) =>
          `Le minimum de ${v.minVotes} s’applique à chaque extrait séparément\u202f: session, législature, thème, chaque type de vote et chaque variante de la fourchette (\`filter.min_counted_votes\`). En dessous, le site n’indique que des nombres, pas de parts.`,
      },
    },

    position: {
      get title() {
        return methodHead.sections.position.title
      },
      lead: (v) =>
        fill(methodHead.sections.position.lead, { sideShare: v.sideShareHalf ? 'la moitié' : v.sideShare, narrowBelow: v.narrowBelow }),
      vizLabel: 'Trois exemples de calcul pour la position d’un groupe',
      options: { yes: 'Oui', no: 'Non', abstain: 'Abstention' },
      counts: (yes, no) => `${yes} oui, ${no} non`,
      result: {
        clear: (option) => option,
        narrow: (option, share) => `${option}, serré (${share})`,
        split: 'divisé, aucun camp',
      },
      more: {
        present: (half) =>
          `Tous les membres présents comptent, abstentions comprises (\`group_position.min_share_for_side\`).${
            half ? ' La moitié exacte suffit, tant qu’aucune autre option n’a autant de voix.' : ''
          }`,
        tie: 'Si les deux options les plus fortes ont autant de voix, le groupe est divisé.',
        noSide: 'Les groupes divisés et les groupes qui s’abstiennent majoritairement ne sont dans aucun camp.',
        narrow: '«\u202fSerré\u202f» n’est qu’un signalement (`group_position.narrow_below`). Il ne change aucun chiffre.',
      },
    },

    axis: {
      get title() {
        return methodHead.sections.axis.title
      },
      get lead() {
        return methodHead.sections.axis.lead
      },
      vizLabel: (council) => `Axe calculé au ${council}, de gauche à droite`,
      center: 'Centre',
      left: 'gauche',
      right: 'droite',
      basis: (sessions) => `Base\u202f: ${sessions}.`,
      more: {
        pairs:
          'Pour chaque paire de groupes, nous comptons combien de fois les deux ont eu la même position. Seuls comptent les votes disputés où aucun des deux n’était divisé.',
        mds: 'Un positionnement multidimensionnel classique sur la distance 1 − concordance donne l’axe (`axis.method`).',
        explained: (council, share) =>
          `Au ${council}, la première dimension explique ${share} des différences. Si cette part est faible, un seul axe ne suffit pas.`,
        direction: (v) =>
          `Le sens est une convention\u202f: le groupe ${v.positiveGroup} se trouve à droite (\`axis.positive_group\`). Ce n’est pas un jugement.`,
        bootstrap: (v) =>
          `Nous vérifions la solidité de l’ordre et du centre avec ${v.bootstrap} échantillons tirés des votes (bootstrap).`,
        centerShare: (council, center, share) => `Au ${council}, ${center} forme le centre dans ${share} des échantillons.`,
        swap: (a, b, share) => `${a} et ${b} échangent leur place dans ${share} des échantillons.`,
        seats: 'Les sièges proviennent de la dernière session de la base. Sinon, les successeurs compteraient en plus des personnes sortantes.',
        display: (order) =>
          `Dans tous les autres graphiques, les groupes figurent dans un ordre fixe, le même dans les deux conseils\u202f: ${order}. Cet ordre est un choix rédactionnel, pour qu’on retrouve chaque groupe au même endroit dans chaque graphique (\`display.group_order\`). Il ne provient pas des données et n’exprime aucune position sur l’axe. Seul l’axe calculé détermine si une majorité va au-delà des camps.`,
        differs: (council, order) => `Ordre calculé au ${council}\u202f: ${order}.`,
      },
    },

    crossCamp: {
      get title() {
        return methodHead.sections.crossCamp.title
      },
      get lead() {
        return methodHead.sections.crossCamp.lead
      },
      scheme: { left: 'À gauche du centre', center: 'Centre', right: 'À droite du centre' },
      schemeLabel: (council) => `Camps au ${council}`,
      examplesTitle: (council, session) => `Les majorités les plus fréquentes au ${council}, ${session}`,
      columns: { majority: 'Majorité', against: 'contre', cross: 'Au-delà des camps', votes: 'Nombre' },
      none: 'aucun',
      outside: 'La position sur l’axe découle du comportement de vote dans la base, pas d’une classification extérieure.',
      more: {
        altIntro: (council, session) => `Voici le chiffre clé avec d’autres définitions (${council}, ${session})\u202f:`,
        columns: { definition: 'Définition', cross: 'Au-delà des camps' },
        defs: {
          main: 'Le centre seul ne forme aucun camp',
          center_counts_right: 'Le centre compte à droite',
          center_counts_left: 'Le centre compte à gauche',
          center_both_sides: 'Le centre compte des deux côtés',
          broad: (share, groups) => `Centre élargi, ${share} de l’étendue (${groups})`,
        },
        why: 'La définition retenue traite les deux côtés de la même façon. Si le centre compte d’un côté, le chiffre dépend du côté choisi. S’il compte des deux côtés, presque toute majorité irait au-delà des camps, parce que le centre est presque toujours dans la majorité. Le centre élargi dépend fortement de la largeur choisie.',
        broad: 'Centre élargi signifie\u202f: tous les groupes proches du milieu de l’axe pondéré par les sièges forment ensemble le centre. La proximité est une part de l’étendue totale (`camps.broad_center_shares`).',
        noSide: 'Les groupes divisés ou qui s’abstiennent ne sont dans aucun camp. Un vote à égalité est écarté.',
      },
    },

    patterns: {
      get title() {
        return methodHead.sections.patterns.title
      },
      lead: (v) => fill(methodHead.sections.patterns.lead, { patternCount: v.patternCount ?? '' }),
      examplesTitle: (council, session) => `Schémas au ${council}, ${session}`,
      columns: { majority: 'Majorité', others: 'Pas dans la majorité', cross: 'Au-delà des camps', count: 'Nombre', share: 'Part' },
      none: 'aucun',
      note: (legislature, other, combinations, covered, counted) =>
        `${legislature ? `Schémas de la ${legislature}e législature. ` : ''}Autres\u202f: ${other === 1 ? '1 vote' : `${other} votes`} dans ${
          combinations === 1 ? '1 autre composition' : `${combinations} autres compositions`
        }. Au total, ${covered} des ${counted} votes comptés suivent les schémas.`,
      more: {
        glyph:
          'Dans le signe d’un schéma, chaque groupe a sa propre colonne, dans l’ordre fixe des groupes. En haut sont remplis les groupes de la majorité, en bas tous les autres. Les schémas sont désignés uniquement par leurs groupes, sans étiquettes comme «\u202fbourgeois\u202f» ou «\u202fcentre-gauche\u202f».',
        rank: 'Quelles compositions sont des schémas, et dans quel ordre, c’est toute la législature qui le détermine (`patterns.count`). En cas d’égalité, l’ordre fixe des groupes décide. Tant que la législature est en cours, les schémas peuvent changer à chaque session. Cela figure alors dans le rapport des changements ([Quand les chiffres changent](#revisions)).',
        type: 'Comme pour chaque vote, l’axe de la législature détermine si un schéma va au-delà des camps ([Au-delà des camps](#cross-camp)).',
        others: (v) =>
          `Les votes avec une autre composition comptent comme «\u202fautres\u202f». La couverture indique quelle part des votes comptés suit l’un des schémas. En dessous de ${v.minVotes} votes comptés, il n’y a que des nombres.`,
        headline: (v) =>
          `Le titre du bilan nomme le schéma le plus fréquent de la session avec son nombre. Le deuxième est mentionné s’il se trouve ${v.closePoints ? `au plus ${v.closePoints} points de pourcentage des votes comptés derrière le premier` : 'de peu derrière le premier'} (\`patterns.close_within\`). Si les deux sont aussi fréquents, le titre nomme les deux. Si une autre composition a été au moins aussi fréquente que le premier schéma, il indique seulement lequel des schémas a été le plus fréquent.`,
        business:
          'Au-dessus des objets, le bilan nomme l’objet avec le plus de votes comptés. Un seul objet avec beaucoup de votes, par exemple le budget, peut représenter une grande partie d’un schéma. C’est pourquoi nous calculons aussi les parts en faisant compter chaque objet autant ([Aucune pondération](#vote-types)).',
      },
    },

    scale: {
      get title() {
        return methodHead.sections.scale.title
      },
      get lead() {
        return methodHead.sections.scale.lead
      },
      examplesTitle: (council, session) => `Point de comparaison au ${council}, ${session}`,
      columns: { metric: 'Chiffre clé', value: 'Valeur', band: 'Bande', position: 'Situation' },
      rows: { cross: 'Au-delà des camps', coverage: 'Couverture des schémas' },
      range: (min, max) => `${min} à ${max}`,
      position: { within: 'dans la fourchette', above: 'plus élevé', below: 'plus bas' },
      provisional: (position) => `jusqu’ici ${position}`,
      basis: (sessions, previous) =>
        previous
          ? `Bande tirée de ${sessions === 1 ? '1 session' : `${sessions} sessions`} de la législature précédente.`
          : `Bande tirée de ${sessions === 1 ? '1 session précédente terminée' : `${sessions} sessions précédentes terminées`} de cette législature.`,
      running: 'La session est en cours, la situation est provisoire.',
      none: 'Il n’y a pas de bande pour cette session.',
      more: {
        basis: (v) =>
          `Une session est terminée lorsque ses données ont été téléchargées après le dernier jour de session. Seules entrent dans la bande les sessions terminées avant celle considérée et comptant au moins ${v.minVotes} votes comptés (\`scale.only_earlier\`). Les sessions spéciales comptent aussi (\`scale.session_types\`). Ainsi, la phrase sur une session antérieure reste la même lorsque de nouvelles sessions s’ajoutent.`,
        minimum: (v) =>
          `Il faut ${v.scaleMinSessions ? `au moins ${v.scaleMinSessions} sessions de ce type` : 'un nombre minimal de sessions de ce type'} (\`scale.min_sessions\`). Sinon, la bande de la législature précédente s’applique, et la phrase le dit. S’il y en a trop peu là aussi, il n’y a ni bande ni situation. Au début d’une législature, la bande manque donc tant que la législature précédente n’est pas évaluée.`,
        rounding: (v) =>
          `Valeur et bande sont ${v.scaleWhole ? 'arrondies au pour cent entier' : 'arrondies'}, comme la page les affiche, et la situation par rapport à la bande repose sur ces valeurs arrondies (\`scale.digits\`). Si la valeur est exactement égale à la plus basse ou à la plus élevée, elle est dans la fourchette.`,
        provisional: 'Pendant une session, la situation est provisoire. La phrase dit alors «\u202fjusqu’ici\u202f» (`scale.position_while_provisional`).',
        below: (v) => `En dessous de ${v.minVotes} votes comptés, il n’y a ni bande ni situation, seulement des nombres.`,
        legislature: 'Pour une législature entière, l’étendue de toutes ses sessions terminées remplace la bande, sans situation.',
        meaning: 'La bande montre seulement ce qui s’est produit lors des sessions précédentes. «\u202fPlus élevé\u202f» ou «\u202fplus bas\u202f» ne veut pas dire meilleur ou pire, et la bande n’est pas une prévision.',
      },
    },

    voteTypes: {
      get title() {
        return methodHead.sections.voteTypes.title
      },
      get lead() {
        return methodHead.sections.voteTypes.lead
      },
      columns: { type: 'Type', votes: 'Comptés', cross: 'Au-delà des camps', share: 'Part' },
      tooFew: 'trop peu',
      businessTypes: { 'Mo.': 'motion', 'Po.': 'postulat', 'Pet.': 'pétition', 'Kt.Iv.': 'initiative cantonale' },
      more: {
        types: (types, rest, byType = null) =>
          `Nous reconnaissons les types à l’objet du vote (\`vote_types\`)\u202f: ${types}.${byType ? ` Si aucun ne correspond, le type de l’objet parlementaire décide (\`vote_types_by_business_type\`)\u202f: ${byType}.` : ''} Tout le reste est classé comme ${rest}.`,
        byBusinessTypeItem: (type, businessTypes) => `${type} pour ${businessTypes}`,
        minimum: (v) => `Le type sert uniquement à la ventilation. Le minimum de ${v.minVotes} s’applique ici aussi.`,
        perBusiness: (v) =>
          `À titre de contrôle, nous calculons aussi le chiffre clé et les parts des schémas en faisant compter chaque objet autant, quel que soit son nombre de votes. Une part n’est indiquée qu’à partir de ${v.minBusinesses} objets (\`filter.min_businesses\`)\u202f; les votes sans objet ne comptent pas.`,
        perBusinessLive: (council, businesses, share) =>
          `Au ${council}\u202f: ${businesses} objets${share ? `, dont ${share} au-delà des camps` : ', trop peu pour une part'}.`,
      },
    },

    topics: {
      get title() {
        return methodHead.sections.topics.title
      },
      lead: (fields) => fill(methodHead.sections.topics.lead, { fields: fields == null ? '' : String(fields) }),
      more: {
        table: (version) =>
          `L’attribution figure dans \`config/topics.yaml\`${version ? `, version ${version}` : ''}. Chaque domaine officiel appartient à un seul domaine thématique. Nous ne désignons pas de thème principal\u202f: tous les domaines thématiques d’un objet ont le même rang. L’attribution a été vérifiée et confirmée. Si elle change, sa version augmente.`,
        counts:
          'Par domaine thématique, il n’y a pour l’instant que des nombres\u202f: combien d’objets et de votes comptés en font partie, sans chiffre clé propre. Un seul objet comptant de nombreux votes, comme le budget, peut constituer presque à lui seul un domaine. Comme un objet peut relever de plusieurs domaines, la somme sur tous les domaines peut dépasser le total. Les votes sans objet n’appartiennent à aucun domaine.',
        filter: 'Le filtre thématique affiche seulement les votes d’un domaine thématique ou les met en évidence. Il ne change aucun chiffre clé.',
      },
    },

    sensitivity: {
      get title() {
        return methodHead.sections.sensitivity.title
      },
      get lead() {
        return methodHead.sections.sensitivity.lead
      },
      vizLabel: 'Chiffre clé avec d’autres seuils et définitions',
      groups: {
        filter: 'Filtre des votes presque unanimes',
        side: 'Seuil pour la position d’un groupe',
        center: 'Définition du centre',
      },
      current: 'en vigueur',
      votes: (n) => `${n} votes`,
      more: {
        same: 'L’axe et le centre restent les mêmes pour ces variantes (`filter.sensitivity_shares`, `group_position.side_share_sensitivity`, `camps.broad_center_shares`).',
        minimum: (v) => `Les variantes avec moins de ${v.minVotes} votes apparaissent sans part, seulement avec le nombre.`,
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
          'Sans voix divergente signifie\u202f: tous les membres présents ont choisi la même option. Avec divergences signifie\u202f: le groupe a une position, mais certains membres ont choisi autrement\u202f; une abstention face à une position oui ou non compte comme divergence. Si la position du groupe est l’abstention, «\u202fsans voix divergente\u202f» ne vaut que si tous les présents se sont abstenus. Divisé signifie\u202f: aucune position. Les votes où aucun membre n’a voté sont comptés à part.',
        index:
          'Dans le détail d’un vote, nous indiquons aussi l’indice d’accord (Agreement Index) de Hix, Noury et Roland (2005). Il va de 0 (voix réparties également entre oui, non et abstention) à 1 (tous ont voté de la même façon). On compte les membres présents d’un groupe avec oui (O), non (N) et abstention (A)\u202f:',
        letters: { yes: 'O', no: 'N', abstain: 'A' },
        formulaLabel: 'Indice d’accord\u202f: le plus grand groupe moins la moitié des autres voix, divisé par toutes les voix',
        example: (top, total, rest, half, result) =>
          `Exemple\u202f: 20 oui, 4 non, 1 abstention. Le plus grand groupe a ${top} voix sur ${total}, les ${rest} autres comptent pour moitié contre\u202f: (${top} − ${half}) / ${total} = ${result}.`,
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
            ? `Le vote exemple est le ${types} le plus récent dans la constellation la plus fréquente\u202f: même majorité, même minorité et mêmes groupes sans camp (\`example_vote\`).`
            : `Le vote exemple est le ${types} le plus récent avec la majorité la plus fréquente (\`example_vote\`).`,
        tie: 'Si deux constellations sont aussi fréquentes l’une que l’autre, c’est celle du vote le plus récent qui compte.',
        fallback: 'S’il n’existe aucun vote de ces types, nous prenons le vote le plus récent de chaque type.',
        together:
          '«\u202fEnsemble dans la majorité\u202f» signifie\u202f: tous les groupes choisis étaient du côté de la majorité. D’autres groupes peuvent aussi en avoir fait partie.',
        seats: 'Les sièges proviennent de la dernière session de l’extrait.',
        counts: (v) => `Ce sont dans les deux cas des nombres. Ils apparaissent donc aussi en dessous du minimum de ${v.minVotes} votes.`,
        or: 'ou',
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
        'Chaque bilan indique les sessions sur lesquelles repose son axe.',
        'Lorsqu’une législature est recalculée, nous comparons le classement de chaque vote avec le dernier état publié. Les changements figurent dans un fichier propre (`aenderungen.json`) dans le téléchargement de la législature et dans la note de publication, de même lorsque les schémas ou leur ordre changent.',
        'Une législature est terminée quand la suivante a commencé et que chacune de ses sessions a été téléchargée après sa fin.',
        'Chaque bilan porte la version des règles et l’état du code avec lesquels il a été calculé. Quand une règle change, sa version augmente.',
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
          `Actuellement, ${label} rédige les textes (identifiant \`${model}\`), via l’interface du prestataire suisse Infomaniak et toujours avec les mêmes consignes fixes.`,
        writerUnknown: 'Chaque texte indique quel modèle l’a rédigé.',
        sources:
          'Les sources sont le titre officiel, la situation initiale et, pour les interventions, le texte déposé, le développement et l’avis du Conseil fédéral. Seuls ces champs sont transmis au modèle. Les comptes rendus de débats de l’ATS n’en font pas partie, car ils décrivent comment le Parlement a débattu et décidé. Politmap le montre à partir des votes.',
        quotes: (button) =>
          `Chaque affirmation s’appuie sur une citation littérale de la source. Le code vérifie que chaque citation s’y trouve et que chaque nombre figure dans une citation ou dans le titre. «\u202f${button}\u202f» montre les citations.`,
        review: (chip) =>
          `Un deuxième modèle d’un autre fabricant vérifie chaque phrase allemande au regard de ses citations. S’il trouve une contradiction ou un fait sans source, le modèle rédacteur corrige la phrase une fois. Si le constat subsiste, le modèle rédacteur réécrit une fois cette partie du texte, et le deuxième modèle vérifie à nouveau. S’il reste encore un constat, cette partie n’est pas publiée, par exemple la version en langage simple\u202f; s’il concerne la courte phrase d’introduction, aucun texte n’est publié. Le français et l’italien sont contrôlés par des règles, par exemple pour qu’ils indiquent les mêmes nombres que l’allemand. Aucune personne ne vérifie les textes avant publication, c’est pourquoi ils portent la mention «\u202f${chip}\u202f». Si une personne a vérifié une langue, cela figure avec la date à côté du texte.`,
        style: 'L’objet avant tout\u202f: des noms seulement s’ils sont pertinents pour l’objet. Pas de jugements, rien sur la façon dont le vote s’est déroulé. Des désignations officielles plutôt que des termes militants.',
        languages:
          'Les textes existent en allemand, en français et en italien. Ils sont rédigés en allemand, puis traduits en français et en italien avec les désignations officielles des Services du Parlement. Chaque texte IA indique le modèle, l’état de vérification, la source et la date de téléchargement.',
        hand: (written, unreviewed, reviewed) =>
          `Si des personnes rédigent elles-mêmes un texte, il porte la mention «\u202f${written}\u202f», sans modèle. Si le texte allemand est rédigé par des personnes, un modèle le traduit en français et en italien. La traduction porte alors la mention «\u202f${unreviewed}\u202f», avec le modèle et la date de la traduction, puis, une fois vérifiée par des personnes, «\u202f${reviewed}\u202f».`,
      },
    },

    limits: {
      get title() {
        return methodHead.sections.limits.title
      },
      items: [
        'Politmap compte quels groupes étaient ensemble dans la majorité. Le chiffre ne dit pas si un résultat est un bon compromis.',
        'Ce qui s’est passé en commission, dans les groupes et dans les discussions avant le vote n’est pas visible.',
        'Un seul axe simplifie. Il décrit le comportement de vote au conseil, pas des programmes de partis.',
        'Les groupes ne sont pas des partis. Un groupe peut réunir plusieurs partis, par exemple le groupe du Centre avec le PEV.',
        'Aucune affirmation sur des parlementaires individuels, aucune prévision.',
      ],
    },

    references: {
      get title() {
        return methodHead.sections.references.title
      },
      items: (v) => [
        'Hix, Simon; Noury, Abdul; Roland, Gérard (2005): Power to the Parties: Cohesion and Competition in the European Parliament, 1979–2001. British Journal of Political Science 35 (2), 209–234.',
        `Règles\u202f: \`config/rules.yaml\`, version ${v.rulesVersion}. Méthode en détail\u202f: \`docs/methode.md\` (en allemand). Le code n’est pas encore public.`,
        'D’où viennent les données et comment elles sont vérifiées\u202f: [Données](@data).',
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
      source: 'Source',
      asOf: 'Récupéré',
      evaluated: 'Analysé',
      counted: 'Votes comptés',
      countedValue: (nr, sr) =>
        [nr != null ? `${nr} au Conseil national` : null, sr != null ? `${sr} au Conseil des États` : null].filter(Boolean).join(', '),
      weekly: (weekday, time) => `Hors session\u202f: chaque ${weekday} à ${time}`,
    },

    source: {
      get title() {
        return dataHead.sections.source.title
      },
      get lead() {
        return dataHead.sections.source.lead
      },
      columns: { rule: 'Condition', how: 'Comment nous la respectons' },
      rows: [
        ['Citer la source', 'Au pied de chaque page et dans chaque téléchargement (fichier QUELLE.txt)'],
        ['Ne pas paraître comme une publication officielle', 'Mention au pied de chaque page, nom et graphisme propres'],
        ['Ne pas modifier le contenu des données', 'Les données brutes sont conservées sans modification, chaque téléchargement comme état distinct. Les analyses sont séparées.'],
        ['Indiquer clairement la date de téléchargement', 'Moment du téléchargement pour chaque bilan, au pied de chaque page et dans chaque téléchargement'],
      ],
      rights: 'Les droits sur les contenus restent aux Services du Parlement. Les conditions in extenso\u202f: [parlement.ch, Open Data Web Services](https://www.parlament.ch/fr/über-das-parlament/faits-donnees-chifrees/open-data-web-services).',
    },

    coverage: {
      get title() {
        return dataHead.sections.coverage.title
      },
      get lead() {
        return dataHead.sections.coverage.lead
      },
      evaluated: (council, sessions) => `Analysé au ${council}\u202f: ${sessions}.`,
      timelineHint: 'Une case correspond à une session ordinaire. Pleine\u202f: analysée\u202f; en pointillé\u202f: pas encore analysée.',
      more: (srSince) => [
        `L’interface n’attribue les votes du Conseil des États à aucune session. Nous les attribuons par la date\u202f: un vote appartient à une session s’il se situe entre son premier et son dernier jour. ${srSince != null ? `Depuis ${srSince}, chaque` : 'Chaque'} vote du Conseil des États tombe dans exactement une session.`,
        'Lorsqu’un siège est vacant, il y a moins de voix individuelles que de sièges. La vérification se fait donc par rapport au résultat de l’interface, pas au nombre de sièges.',
        'Pour certains votes, l’interface ne fournit pas d’objet avec numéro. Ils comptent comme tous les autres, mais apparaissent sans lien vers Curia Vista.',
      ],
    },

    pipeline: {
      get title() {
        return dataHead.sections.pipeline.title
      },
      get lead() {
        return dataHead.sections.pipeline.lead
      },
      schemeLabel: 'Déroulement de l’interface jusqu’au site',
      steps: [
        { id: 'fetch', title: 'Téléchargement', sub: 'sur ws.parl.ch' },
        { id: 'raw', title: 'Données brutes', sub: 'sans modification, avec l’heure' },
        { id: 'tables', title: 'Tableaux', sub: 'groupe, objet, vote, voix' },
        { id: 'metrics', title: 'Chiffres clés', sub: 'selon les règles' },
        { id: 'check', title: 'Rapport de contrôle', sub: 'deuxième calcul indépendant' },
        { id: 'site', title: 'Site', sub: 'fichiers à afficher et à télécharger' },
      ],
      more: {
        loaded: 'Sont chargés les sessions, les votes des deux conseils avec les voix individuelles, les objets et leurs domaines.',
        codesIntro: 'Voici comment comptent les codes de vote de l’interface\u202f:',
        columns: { code: 'Code', meaning: 'Signification', counts: 'Compte comme' },
        codes: [
          ['+', 'Oui', 'Oui'],
          ['−', 'Non', 'Non'],
          ['=', 'Abstention', 'Abstention'],
          ['0', 'n’a pas participé', 'sans voix'],
          ['E', 'excusé', 'sans voix'],
          ['X', 'présent, sans voter (rare, Conseil des États)', 'sans voix'],
          ['P', 'présidence', 'ne compte pour aucun groupe'],
        ],
        unknown: 'Un code inconnu interrompt le traitement, plutôt que de compter faux en silence.',
        sums: (nr, sr) =>
          `Pour chaque vote, les voix individuelles doivent correspondre, code par code, au résultat que l’interface indique elle-même. Il n’y a jamais plus de voix individuelles que de sièges${nr != null && sr != null ? ` (${nr} ou ${sr})` : ''}. Sinon, le traitement s’interrompt et rien n’est publié.`,
        final: 'Un bilan n’est terminé que si le téléchargement a eu lieu après le dernier jour de session (heure de Zurich). Avant, il est provisoire.',
        checks:
          'Le deuxième programme ne partage aucun code avec l’analyse. Il recalcule à partir des données brutes le chiffre clé, le classement de chaque vote et les positions des groupes, et vérifie des règles comme «\u202fpas de parts sous le minimum\u202f» et «\u202fchaque citation d’un texte IA figure mot pour mot dans la source\u202f». Une erreur bloque une publication automatique.',
      },
    },

    updates: {
      get title() {
        return dataHead.sections.updates.title
      },
      lead: (times, weekday, weeklyTime, checks = null) =>
        times && checks
          ? `Pendant une session, nous vérifions de ${checks.from} à ${checks.until} (heure de Zurich) toutes les ${checks.interval} minutes s’il y a de nouveaux votes, et ne téléchargeons les données que dans ce cas. Si une séance se prolonge, nous continuons tant que de nouveaux votes arrivent. En outre, nous téléchargeons tout chaque jour à ${times}, et une dernière fois le lendemain de la fin de la session. En dehors des sessions, une fois par semaine${
              weekday && weeklyTime ? `, le ${weekday} à ${weeklyTime}` : ''
            }.`
          : times
          ? `Pendant une session, nous téléchargeons les données chaque jour à ${times} (heure de Zurich), et une dernière fois le lendemain de la fin de la session. En dehors des sessions, une fois par semaine${
              weekday && weeklyTime ? `, le ${weekday} à ${weeklyTime}` : ''
            }.`
          : 'Pendant une session, nous téléchargeons les données plusieurs fois par jour, en dehors des sessions une fois par semaine.',
      gate: 'Les mises à jour automatiques ne sont publiées que si le rapport de contrôle ne montre aucune erreur. Sinon, le dernier état contrôlé reste en ligne. La ligne de source au pied de chaque page indique quand les données affichées ont été récupérées.',
      weekdays: ['lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi', 'dimanche'],
      why: 'Les Services du Parlement ne signalent pas eux-mêmes les nouvelles données. Nous interrogeons donc l’interface régulièrement, à intervalles courts pendant les séances et en plus à heures fixes.',
    },

    downloads: {
      get title() {
        return dataHead.sections.downloads.title
      },
      get lead() {
        return dataHead.sections.downloads.lead
      },
      items: [
        'le bilan en JSON, exactement le fichier que lit le site\u202f;',
        'les données brutes du téléchargement sous forme d’archive (`rohdaten.tar.gz`), sans modification, avec un fichier QUELLE.txt (source, moment du téléchargement, mention «\u202fpas une publication officielle\u202f»). Parce qu’elles ne sont pas modifiées, les données brutes contiennent aussi les noms des parlementaires, tels que l’interface les fournit. Politmap ne les analyse pas.',
      ],
      legislature:
        'Pour chaque législature s’ajoute un paquet\u202f: le bilan de la législature, les données brutes de toutes les sessions, tous les rapports (sessions et domaines) et la liste des classements modifiés (`aenderungen.json`).',
      later: 'Il n’y a pas encore de téléchargements pour cet état.',
      link: (session) => `Données brutes et bilan, ${session}`,
      more: ['Encodage UTF-8, dates et heures selon ISO 8601, horodatages en UTC.', 'Structure des fichiers JSON\u202f: contrat de données `web/src/data/types.ts`.'],
    },

    versions: {
      get title() {
        return dataHead.sections.versions.title
      },
      get lead() {
        return dataHead.sections.versions.lead
      },
      columns: { what: 'Quoi', file: 'Fichier', state: 'État' },
      rows: {
        rules: 'Règles (seuils, définitions)',
        texts: 'Textes IA (modèles, contrôles)',
        prompts: 'Demandes au modèle',
        schedule: 'Calendrier des téléchargements',
        code: 'Code',
        snapshot: 'Données brutes',
        topics: 'Domaines thématiques (attribution des domaines officiels)',
      },
      files: { code: 'Commit Git', snapshot: 'Moment du téléchargement (UTC)', prompts: '`config/prompts/`' },
      after: 'Quand une règle change, sa version augmente. Les chiffres clés ne dépendent que des règles, des données brutes et du code\u202f; les textes IA et le calendrier ne changent aucun chiffre, les domaines thématiques seulement les nombres par domaine. Pour les textes IA figurent toutes les versions avec lesquelles les textes affichés ont été rédigés.',
    },

    license: {
      get title() {
        return dataHead.sections.license.title
      },
      items: [
        'Les analyses et graphiques de Politmap sont placés sous licence [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/deed.fr). Leur réutilisation et leur adaptation sont autorisées, y compris à des fins commerciales, à condition de citer Politmap comme source.',
        'Le code est consultable publiquement afin que chaque chiffre puisse être vérifié. Tous les droits restent réservés\u202f: le lire et l’exécuter pour refaire les calculs est permis, le copier et le réutiliser ne l’est pas.',
        'Les données et textes officiels des Services du Parlement n’en font pas partie. Leurs conditions continuent de s’appliquer, y compris dans nos téléchargements de données brutes.',
        'Les pictogrammes des domaines thématiques reposent sur [Lucide](https://lucide.dev) (licence ISC). Les textes de licence de tous les composants de tiers, c’est-à-dire bibliothèques logicielles, polices et pictogrammes, figurent dans un [fichier séparé](/third-party-licenses.txt).',
      ],
      cite: (asOf, v) =>
        `Citer ainsi\u202f: «\u202fPolitmap, analyse de données des Services du Parlement de l’Assemblée fédérale, Berne. Téléchargement ${asOf}, règles ${v}.\u202f»`,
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
    details: 'En détail',
    jump: (title) => `Aller à la section ${title}`,
  },

  dataBoard: {
    live: {
      label: 'Contrôle des nouveaux votes',
      state: {
        active: (n) => `Actif · toutes les ${n} minutes`,
        grace: 'Prolongation',
        paused: 'En pause',
        delayed: 'En retard',
      },
      sub: {
        active: (until) => `jusqu’à ${until}, puis tant que l’on vote`,
        grace: (until) => (until ? `pour l’instant jusqu’à ${until}, plus longtemps si l’on continue de voter` : 'tant que l’on vote'),
        paused: (next) => (next ? `prochaine mise à jour complète ${next}` : 'aucune mise à jour complète prévue'),
        delayed: 'Un contrôle n’a pas eu lieu. Les données affichées restent valables.',
      },
      lastCheck: 'Dernier contrôle',
      lastFull: 'Dernière mise à jour complète',
      none: 'pas encore de signal',
      time: (t) => t,
      dayTime: (day, t) => `${day}, ${t}`,
      nextCheck: (t) => `prochain ${t}`,
      notAccepted: 'non lancé',
      nextFull: (when) => `prochaine ${when}`,
      today: 'aujourd’hui',
      tomorrow: 'demain',
      yesterday: 'hier',
      date: (weekday, day) => `${weekday} ${day}`,
      wait: 'L’état actuel du contrôle s’affiche dès que la page est chargée dans le navigateur.',
    },
    today: {
      title: 'Récupération aujourd’hui',
      sub: 'Quand nous récupérons les données et si le contrôle est en cours. Heures de Zurich.',
      weekTitle: 'Récupération cette semaine',
      hint: {
        neutral: 'Voici le déroulement d’un jour de session.',
        session: 'Aujourd’hui est un jour de session\u202f: mises à jour complètes à heures fixes et, entre-temps, contrôle des nouveaux votes.',
        closing: 'La session s’est terminée hier. Aujourd’hui, il n’y a plus que les mises à jour complètes, sans contrôle entre-temps.',
        closingGrace: (until) =>
          `La session s’est terminée hier, la prolongation dure encore${until ? ` jusqu’à ${until}` : ''}. Ensuite, il n’y aura plus aujourd’hui que les mises à jour complètes.`,
        closingDone: (next) => `La session s’est terminée hier, les mises à jour complètes d’aujourd’hui sont passées. La prochaine est prévue ${next}.`,
        night: (until) => `La prolongation d’hier dure encore${until ? ` jusqu’à ${until}` : ''}. Ensuite commence aujourd’hui un nouveau jour de session.`,
        week: (next) => `Jusqu’à la prochaine session, une mise à jour complète par semaine suffit. La prochaine est prévue ${next}.`,
        sample: 'Aujourd’hui n’est pas un jour de session. Voici le déroulement d’un jour de session.',
      },
      at: {
        today: (time) => `aujourd’hui à ${time}`,
        day: (weekday, day, time) => `le ${weekday} ${day} à ${time}`,
      },
      aria: (times, n, from, until) =>
        `Récupérations un jour de session\u202f: mises à jour complètes à ${times}, entre-temps contrôle toutes les ${n} minutes de ${from} à ${until}, puis prolongation tant que l’on vote.`,
      ariaClosing: (times) => `Lendemain de la fin de la session\u202f: mises à jour complètes à ${times}, sans contrôle entre-temps.`,
      ariaWeek: (from, to) => `Mises à jour complètes prévues du ${from} au ${to}.`,
      ariaWeekly: (at) => `Mise à jour hebdomadaire ${at}.`,
      ariaDays: (days, times) => `Jours de session ${days}\u202f: mises à jour à ${times}, contrôle entre-temps.`,
      ariaAfter: (day, times) => `Lendemain de la fin de la session, ${day}\u202f: mises à jour à ${times}.`,
      ariaNext: (at) => `Prochaine mise à jour complète ${at}.`,
      now: (t) => `maintenant ${t}`,
      next: (t) => `prochaine ${t}`,
      legend: {
        full: 'Mise à jour complète\u202f: récupérer, calculer, contrôler, publier',
        check: 'Contrôle\u202f: y a-t-il de nouveaux votes\u202f?',
        small: (times) => `Mise à jour complète à ${times}`,
        sessionDay: 'Jour de session',
        window: (from, until) => `Plage de contrôle ${from}–${until}`,
        grace: 'Prolongation, tant que le conseil vote encore',
      },
      cards: {
        current: 'maintenant',
        active: { title: 'Actif', line: (n) => `Contrôle toutes les ${n} minutes`, text: (from, until) => `Jour de session, de ${from} à ${until}` },
        grace: {
          title: 'Prolongation',
          line: (until) => (until ? `Contrôle jusqu’à ${until}` : 'Contrôle tant que l’on vote'),
          text: (until, minutes) => `Après ${until}, tant que le dernier vote date de moins de ${minutes} minutes`,
        },
        paused: { title: 'En pause', line: (next) => (next ? `Prochaine mise à jour complète ${next}` : 'Aucune mise à jour complète prévue'), text: 'Hors session et la nuit' },
        delayed: {
          title: 'En retard',
          line: (ago) => (ago ? `Dernier contrôle il y a ${ago}` : 'Contrôle manquant'),
          text: 'Un contrôle n’a pas eu lieu. Les données affichées restent valables.',
        },
      },
      ago: (minutes) => (minutes < 60 ? `${minutes} minutes` : `${Math.floor(minutes / 60)} h`),
      why: (n) =>
        `Les Services du Parlement ne signalent pas eux-mêmes les nouvelles données. Les jours de session, nous vérifions donc toutes les ${n} minutes s’il y a de nouveaux votes. La mise à jour complète ne démarre qu’alors, et les chiffres ne sont publiés qu’avec un rapport de contrôle au vert.`,
    },
    evaluated: {
      title: 'Ce qui est analysé',
      sub: 'Les données elles-mêmes\u202f: source, session analysée et nombre de votes comptés.',
      sourceText: 'Service web Open Data ws.parl.ch. Les données brutes restent inchangées, chaque récupération est conservée séparément.',
      conditions: 'Conditions des Services du Parlement',
      chips: ['Source citée', 'Non officiel', 'Non modifié', 'Heure de récupération indiquée'],
      running: (end) => `La session dure jusqu’au ${end}. Elle sera ensuite terminée.`,
      closed: (end) => `Tous les jours de séance jusqu’au ${end} sont analysés.`,
      rules: (v) => `Règles ${v}`,
      downloads: 'Téléchargements',
      countedNote: (share) => `Comptés\u202f: votes disputés, le camp minoritaire atteint au moins ${share}`,
      of: (total) => `sur ${total} comptés`,
      notCounted: (n) => `${n} non comptés (presque unanimes ou égalité des voix)`,
      lastVote: (t) => `dernier vote ${t}`,
      fetched: (t) => `récupéré ${t}`,
      barLabel: (council, counted, total) => `${council}\u202f: ${counted} votes comptés sur ${total}`,
    },
    coverage: {
      ofSessions: (total) => `sur ${total} sessions`,
      special: (n) => (n === 1 ? 'plus une session spéciale' : `plus ${n} sessions spéciales`),
      since: (session) => `analysé depuis la ${session}`,
      hint: (leg) => `Une case est une session ordinaire de la ${leg}e législature. Pleine\u202f: analysée, en pointillé\u202f: à venir.`,
      gridLabel: (council, done, total) => `${council}\u202f: ${done} sessions ordinaires analysées sur ${total}`,
    },
    pipelineNote: 'Les mises à jour automatiques ne sont publiées que si le rapport de contrôle ne signale aucune erreur. Sinon, le dernier état contrôlé reste en ligne.',
    rest: {
      title: 'Téléchargements, versions, licence',
      downloads: 'Téléchargements',
      downloadsText: 'Bilan en JSON et données brutes par session, paquet par législature, toujours avec QUELLE.txt',
      versions: 'Versions',
      versionsText: (parts) => parts.join(' · '),
      rules: (v) => `Règles ${v}`,
      topics: (v) => `Domaines ${v}`,
      schedule: (v) => `Calendrier ${v}`,
      code: (v) => `Code ${v}`,
      license: 'Licence et citation',
      licenseText: 'Analyses sous CC BY 4.0, code consultable avec droits réservés, données selon les conditions des Services du Parlement',
      errorTitle: 'Une erreur\u202f?',
      errorText: 'Merci de nous la signaler\u202f: nous indiquons les corrections.',
      errorLink: 'Signaler une erreur',
    },
    detailsTitle: 'Toutes les indications en détail',
  },

  methodBoard: {
    stepsLabel: 'Étape par étape',
    threshold: 'Seuil',
    thresholdUnit: 'au moins pour le camp minoritaire',
    thresholdText: (min) => `Les votes presque unanimes ne disent rien sur qui forme une majorité avec qui. Nous n’indiquons des parts qu’à partir de ${min} votes comptés.`,
    countedOf: (total) => `sur ${total} comptés`,
    sessionCouncil: (session, council) => `${session}, ${council}`,
    position: {
      yes: 'Oui',
      narrow: (share) => `Oui, de justesse (${share})`,
      split: 'divisé, aucun camp',
      votes: (y, n) => `${y} oui, ${n} non`,
      note: (side, narrow) =>
        `L’option doit réunir au moins ${side} des membres présents.${narrow ? ` En dessous de ${narrow}, nous qualifions la position de serrée.` : ''}`,
      half: 'la moitié',
      barLabel: (y, n, label) => `${y} oui, ${n} non\u202f: ${label}`,
    },
    axis: {
      note: (council, leg) => `${council}, ${leg}. Largeur = sièges. Centre\u202f: le groupe qui occupe les sièges du milieu (encadré).`,
      seats: (abbr, seats, center) => `${abbr}\u202f: ${seats} sièges${center ? ', centre de l’axe' : ''}`,
    },
    more: 'Plus sur la méthode',
    detailsTitle: 'Les règles en détail',
  },

  aboutBoard: {
    notTitle: 'Ce que Politmap n’est pas',
    not: ['Parlementaires individuels', 'Classements', 'Prévisions', 'Aide au vote', 'Publication officielle'],
    notLabel: 'Ce que Politmap n’est pas',
    pilotChip: 'Pilote',
    groupTitle: 'Nom, langues, qui est derrière',
    privacyText: 'Aucune donnée requise, pas de cookies, rien de tiers.',
    privacyLink: 'Vers la protection des données',
    originTitle: 'Comment tout a commencé',
    originEyebrow: 'Origine',
    originHeading: 'Politmap est né d’un travail de diplôme',
    originText: 'Politmap remonte au travail de diplôme «\u202fPolitik für alle!\u202f» de Sario Haladjian, Interaction Design HF à la Schule für Gestaltung Zürich, 2024. Ce travail pensait la politique comme un tout, en un seul lieu\u202f: élections, votations, signatures pour les initiatives et les référendums et ce qui se passe au Parlement. Politmap en reprend une partie, qui forme des majorités avec qui au Parlement, ainsi que le design system.',
    originLink: 'Vers le travail de diplôme',
    newTab: '(s’ouvre dans un nouvel onglet)',
    stepsLabel: 'Étapes de Politmap',
    done: 'atteint',
    upcoming: 'prévu',
    // Stationen: Jahreszahlen sind feste Tatsachen, keine Zahlen aus Regeln oder Daten (digits-allow.json)
    steps: [
      { when: '2024', title: 'Travail de diplôme «\u202fPolitik für alle!\u202f»', text: 'Interaction Design HF, Schule für Gestaltung Zürich. La politique comme un tout, en un seul lieu.', done: true },
      { when: 'Décembre 2026', title: 'Pilote', text: 'Premier bilan de session avec des données réelles, les deux conseils, selon des règles publiques.', done: true },
      { when: 'Automne 2027', title: 'Bilan de législature', text: 'Toute la 52e législature en un coup d’œil.', done: false },
    ],
  },

  strategyBoard: {
    toolsChip: 'En cours',
    contactTitle: 'Une question aux données\u202f?',
    contactButton: 'Demande par e-mail',
  },

  privacy: {
    title: 'Aucune donnée requise',
    facts: ['Pas de compte', 'Pas de formulaire', 'Pas de cookies', 'Rien de tiers', 'Serveur en Suisse'],
    detailsTitle: 'En détail',
  },
  strategy: localize(strategy, 'fr', 'strategy'),
  about: localize(about, 'fr', 'about'),
  // Werkstatt: drei kurze Erklärungen je Frage (content/seiten/workshop.json), nach id der Frage
  workshop: {
    labels: { what: 'De quoi il s’agit', says: 'Ce que cela montre', use: 'À quoi cela sert' },
    get explain() {
      return explainById(localize(workshop, 'fr', 'workshop').items)
    },
  },
}

export default pages
