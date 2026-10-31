import {
  cleanNumber,
  columnLocked,
  createToken,
  imageActionAllowed,
  readSheetItems,
  stripCopiedIdentity,
} from '../src/composables/useUniverItems.js'

const columns = [
  { key: 'seq_no', type: 'text', groupEditable: true },
  { key: 'part_name', type: 'text', groupEditable: true },
  { key: 'image', type: 'image' },
  { key: 'quantity', type: 'number' },
  { key: 'unit_price', type: 'number' },
  { key: 'amount', type: 'computed', display: (row) => (row.row_type === 'group' ? '' : row.amount || '') },
]

function blankItem(overrides = {}) {
  return {
    id: null,
    row_type: 'item',
    image_id: null,
    image_url: '',
    stock_item: null,
    seq_no: '',
    part_name: '',
    quantity: '',
    unit_price: '',
    amount: '',
    ...overrides,
  }
}

function recalcRow(row) {
  if (row.row_type === 'group') {
    row.amount = ''
    return
  }
  const qty = Number(row.quantity)
  const price = Number(row.unit_price)
  row.amount = Number.isFinite(qty) && Number.isFinite(price) && row.quantity !== '' && row.unit_price !== ''
    ? (qty * price).toFixed(5)
    : ''
}

function assert(name, condition) {
  if (!condition) {
    console.error('FAIL', name)
    process.exitCode = 1
  } else {
    console.log('OK', name)
  }
}

assert('cleanNumber strips grouping', cleanNumber('₩1,234.50').value === '1234.5')
assert('cleanNumber rejects text', cleanNumber('abc').ok === false)

const group = blankItem({ row_type: 'group', part_name: '组' })
assert('group quantity locked', columnLocked(columns[3], group, true, (row) => row.row_type === 'group'))
assert('group name writable', columnLocked(columns[1], group, true, (row) => row.row_type === 'group') === false)
assert('computed locked', columnLocked(columns[5], blankItem(), true, () => false))
assert('image locked', columnLocked(columns[2], blankItem(), true, () => false))
assert('image upload allowed when writable', imageActionAllowed(columns[2], blankItem(), true, () => false))
assert('image upload blocked when readonly', imageActionAllowed(columns[2], blankItem(), false, () => false) === false)
assert('image upload blocked on group', imageActionAllowed(columns[2], group, true, (row) => row.row_type === 'group') === false)
assert('readonly locks text', columnLocked(columns[1], blankItem(), false, () => false))

const token = createToken({ id: 17, row_type: 'item' })
const meta = new Map([
  [token, { id: 17, row_type: 'item', image_id: 9, image_url: 'https://oss.example/a.jpg', stock_item: 3 }],
])
const copied = stripCopiedIdentity(meta.get(token), columns)
assert('copy strips image', copied.image_id == null && copied.image_url === '' && copied.id == null && copied.stock_item === 3)

const result = readSheetItems({
  rows: [
    [token, '1', '螺丝', '', '2', '3.5', '999'],
    [token, '1', '螺丝', '', '2', '3.5', '999'],
    ['', '2', '分组', '', '8', '8', '1'],
  ],
  columns,
  meta,
  blankItem,
  recalcRow,
  isGroupRow: (row) => row.row_type === 'group',
})

assert('keeps first id and image', result.items[0].id === 17 && result.items[0].image_id === 9)
assert('recalc ignores pasted amount', result.items[0].amount === (2 * 3.5).toFixed(5))
assert('duplicate is a new row without image', result.items[1].id == null && result.items[1].image_id == null && result.items[1]._sheetToken !== token)
assert('duplicate clears image cells', result.imageClears.some((item) => item.rowIndex === 1))
const groupRow = result.items[2]
groupRow.row_type = 'group'
assert('blank identity becomes new token', result.tokenEdits.some((item) => item.rowIndex === 2))

const groupRead = readSheetItems({
  rows: [[createToken({ id: 4, row_type: 'group' }), 'A', '包装', '', '9', '9', '88']],
  columns,
  meta: new Map(),
  blankItem,
  recalcRow,
  isGroupRow: (row) => row.row_type === 'group',
})
assert('group keeps type and clears amount', groupRead.items[0].row_type === 'group' && groupRead.items[0].amount === '' && groupRead.items[0].quantity === '')
assert('group name is read', groupRead.items[0].part_name === '包装' && groupRead.items[0].seq_no === 'A')

if (process.exitCode) process.exit(process.exitCode)
console.log('univer item checks passed')
