import Quill from 'quill'

const Embed = Quill.import('blots/embed')

class MentionBlot extends Embed {
  static create(value) {
    const node = super.create()
    const id = value?.id
    const label = value?.display_name || value?.username || ''
    node.setAttribute('data-mention-user-id', String(id ?? ''))
    node.classList.add('mention')
    node.setAttribute('contenteditable', 'false')
    node.innerText = `@${label}`
    return node
  }

  static value(node) {
    return {
      id: Number(node.getAttribute('data-mention-user-id')),
      display_name: (node.innerText || '').replace(/^@/, ''),
    }
  }
}

MentionBlot.blotName = 'mention'
MentionBlot.tagName = 'SPAN'
MentionBlot.className = 'mention'

let registered = false

export function registerMentionBlot(QuillCtor = Quill) {
  if (registered && QuillCtor === Quill) return
  try {
    QuillCtor.register(MentionBlot)
    if (QuillCtor === Quill) registered = true
  } catch {
    /* already registered */
  }
}

export function extractMentionUserIds(htmlOrRoot) {
  const ids = new Set()
  let nodes = []
  if (typeof htmlOrRoot === 'string') {
    const doc = new DOMParser().parseFromString(htmlOrRoot || '', 'text/html')
    nodes = [...doc.querySelectorAll('.mention[data-mention-user-id], span[data-mention-user-id]')]
  } else if (htmlOrRoot?.querySelectorAll) {
    nodes = [...htmlOrRoot.querySelectorAll('.mention[data-mention-user-id], span[data-mention-user-id]')]
  }
  for (const node of nodes) {
    const id = Number(node.getAttribute('data-mention-user-id'))
    if (Number.isFinite(id) && id > 0) ids.add(id)
  }
  return [...ids]
}
