// Small shared helpers for the D3 chart components.
import { ref, onMounted, onBeforeUnmount } from 'vue'

// Reactive width of an element (charts are horizontally responsive with a
// fixed height; D3 redraws on resize).
export function useWidth(elRef, fallback = 600) {
  const width = ref(fallback)
  let ro
  onMounted(() => {
    ro = new ResizeObserver(entries => {
      const w = entries[0].contentRect.width
      if (w > 0) width.value = w
    })
    ro.observe(elRef.value)
  })
  onBeforeUnmount(() => ro?.disconnect())
  return width
}

// 79.327 -> "1:19.327"
export function fmtLap(s) {
  if (s == null) return '—'
  const m = Math.floor(s / 60)
  const rest = (s - m * 60).toFixed(3).padStart(6, '0')
  return m > 0 ? `${m}:${rest}` : rest
}

// 0.109 -> "+0.109s"
export function fmtGap(s, digits = 3) {
  if (s == null) return '—'
  return `${s >= 0 ? '+' : '−'}${Math.abs(s).toFixed(digits)}s`
}

// Index of the value in a sorted array closest to v (binary search).
export function nearestIndex(arr, v) {
  let lo = 0, hi = arr.length - 1
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1
    if (arr[mid] < v) lo = mid; else hi = mid
  }
  return v - arr[lo] < arr[hi] - v ? lo : hi
}
