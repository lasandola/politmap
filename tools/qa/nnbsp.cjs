// Ersetzt in String- und Template-Literalen den normalen Leerschlag vor : ; ? ! durch  
const ts = require(require('path').join(__dirname, '../../web/node_modules/typescript'))
const fs = require('fs')
const file = process.argv[2]
const src = fs.readFileSync(file, 'utf8')
const sf = ts.createSourceFile(file, src, ts.ScriptTarget.Latest, true, ts.ScriptKind.TS)
const ranges = []
const visit = (n) => {
  const k = n.kind
  if (k === ts.SyntaxKind.StringLiteral || k === ts.SyntaxKind.NoSubstitutionTemplateLiteral) ranges.push([n.getStart(sf) + 1, n.getEnd() - 1])
  else if (k === ts.SyntaxKind.TemplateHead) ranges.push([n.getStart(sf) + 1, n.getEnd() - 2])
  else if (k === ts.SyntaxKind.TemplateMiddle) ranges.push([n.getStart(sf) + 1, n.getEnd() - 2])
  else if (k === ts.SyntaxKind.TemplateTail) ranges.push([n.getStart(sf) + 1, n.getEnd() - 1])
  ts.forEachChild(n, visit)
}
visit(sf)
ranges.sort((a, b) => b[0] - a[0])
let out = src, count = 0
for (const [s, e] of ranges) {
  const seg = out.slice(s, e)
  const rep = seg
    .replace(/ ([:;!?])/g, (_, p) => { count++; return '\\u202f' + p })
    .replace(/« /g, () => { count++; return '«\\u202f' })
    .replace(/ »/g, () => { count++; return '\\u202f»' })
  out = out.slice(0, s) + rep + out.slice(e)
}
fs.writeFileSync(file, out)
console.log('ersetzt', count)
