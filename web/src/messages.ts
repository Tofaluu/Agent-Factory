import type { Alert, Ticket } from './types'
import { plural, toolWords } from './words'

/** What to paste to an agent about an alert, and to whom. Fixed texts filled in from the records: no AI writes them. */
export function messageFor(a: Alert, tickets: Ticket[]): { to: string; text: string } | null {
  const id = a.about ?? '',
    worker = tickets.find((t) => t.id === id)?.assigned ?? '',
    to = /claude/i.test(worker) ? 'Claude' : /codex/i.test(worker) ? 'Codex' : 'the agent'
  switch (a.kind) {
    case 'loop':
      return {
        to,
        text: `${id} (${a.title}) was sent back ${plural(a.level, 'time')}${a.detail ? `, and “${a.detail}” came back in ${a.amount} of those reviews` : ''}. Before another fix:
1. Read every review on the ticket and name the one cause its findings share.
2. Say whether the approach or the ticket itself has to change, and change that instead of adding one more case.
3. Look for other cases of that cause yourself, beyond the reviewer's examples, and test them.
Then send it for review and say what is different about the approach.`,
      }
    case 'unmerged':
      return {
        to,
        text: `${id} (${a.title}) is approved but not merged. Merge it by the usual procedure, or tell me what stops it.`,
      }
    case 'slow':
      return {
        to: 'the agent',
        text: `The ${a.detail} of ${id} has run far longer than the usual ${plural(a.amount ?? 0, 'minute')} without a result. Check whether it is still running. If it stopped, tell me why and start it again.`,
      }
    case 'check':
      return {
        to: 'the agent',
        text: `${id} failed ${plural(a.level, 'time')} this week, in ${plural(a.amount ?? 0, 'ticket')}${a.detail === 'timeout' ? ', each time because it ran out of time' : ''}. Find out whether the test, the computer or the work is at fault, and fix that cause. Do not make the test weaker to get it to pass.`,
      }
    case 'conversation':
      return {
        to: toolWords[a.title as 'codex' | 'claude'],
        text: `This conversation has become long and expensive, so I want to go on in a fresh one. Finish the step you are on and commit it. Then write down in the project's own notes what a new conversation needs: what is done, what comes next, what you learned that is written nowhere yet, and what is still running. Tell me when that is done, and give me the first message for the new conversation.`,
      }
    case 'limit':
      return {
        to: toolWords[a.title as 'codex' | 'claude'],
        text:
          a.detail === 'early'
            ? `At this pace the usage limit runs out before it resets. Tell me which of the work ahead matters most, what can wait until the reset, and how you will use less: fewer agents at once, a fresh conversation, shorter outputs.`
            : `${a.amount}% of the usage limit is used. Finish and commit the step you are on and start nothing large. Write down what comes next, so that the work can go on after the reset.`,
      }
    case 'quiet':
      return {
        to: 'the agent',
        text: `These tickets are unfinished and nothing has happened to them for days: ${a.title}. Read each one and tell me in one line per ticket: finish it, set it aside, or close it, and why. Do not start on them yet.`,
      }
    default:
      return null
  }
}
