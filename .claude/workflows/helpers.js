export const meta = {
  name: 'helpers',
  description: 'Run one first mate task with several helpers at once, each on the helper file its level names',
  whenToUse: 'A task that splits into three or more independent parts, after the captain agreed to a workflow',
  phases: [{ title: 'Work', detail: 'one helper per part' }],
}
// args: { header, level, parts: [{ label, brief, level? }] }
// header is what `./fm start KEY --in workflow` printed; level is hard, normal or simple.
if (!args || typeof args.header !== 'string' || !args.header.startsWith('fm-task:') || !Array.isArray(args.parts) || !args.parts.length) {
  throw new Error('Pass args { header, level, parts: [{ label, brief }] }. The header is what ./fm start KEY --in workflow prints.')
}
const LEVELS = ['hard', 'normal', 'simple']
// This computer's models, from the header's line "fm-models: hard=opus/high normal=.. simple=.."
const line = (args.header.match(/^fm-models: (.*)$/m) || [])[1] || ''
const MODELS = Object.fromEntries(line.split(' ').filter(Boolean).map(entry => {
  const [level, model, effort] = entry.split(/[=/]/)
  return [level, { ...(['opus', 'sonnet', 'haiku', 'fable'].includes(model) && { model }), ...(effort && { effort }) }]
}))
const levelOf = part => (LEVELS.includes(part.level) ? part.level : LEVELS.includes(args.level) ? args.level : 'normal')
phase('Work')
const reports = await parallel(args.parts.map((part, i) => () =>
  agent(args.header + part.brief, { label: part.label || 'part ' + (i + 1), phase: 'Work', agentType: 'helper-' + levelOf(part), ...MODELS[levelOf(part)] })
    .then(report => ({ part: part.label || 'part ' + (i + 1), helper: 'helper-' + levelOf(part), report }))))
const done = reports.filter(Boolean)
log(done.length + ' of ' + args.parts.length + ' helpers reported')
return { reported: done, missing: args.parts.length - done.length }
