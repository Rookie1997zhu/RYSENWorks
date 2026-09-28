export function approvalErrorText(err, t, te) {
  const code = err?.code
  if (code && te(`errors.${code}`)) {
    return t(`errors.${code}`, { remaining: err?.errors?.remaining || '' })
  }
  return err?.message || t('common.requestFailed')
}
