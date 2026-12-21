<script setup>
// Stylized top-view F1 car used by the season-advantage illustration.
// Self-contained SVG (no external image assets), tinted per driver.
defineProps({ color: { type: String, default: '#888' }, size: { type: Number, default: 64 } })
</script>

<template>
  <svg :width="size" :height="size * 0.42" viewBox="0 0 120 50">
    <!-- wheels -->
    <g fill="#22272e" stroke="#3a444f" stroke-width="1">
      <rect x="18" y="2"  width="16" height="10" rx="3" />
      <rect x="18" y="38" width="16" height="10" rx="3" />
      <rect x="86" y="1"  width="18" height="12" rx="3" />
      <rect x="86" y="37" width="18" height="12" rx="3" />
    </g>
    <!-- body -->
    <g :fill="color">
      <rect x="2"  y="20" width="10" height="10" rx="2" />                <!-- nose tip -->
      <path d="M12 22 L46 18 L46 32 L12 28 Z" />                          <!-- nose -->
      <path d="M46 14 L84 12 L96 20 L96 30 L84 38 L46 36 Z" />            <!-- chassis -->
      <rect x="104" y="8" width="8" height="34" rx="2" />                 <!-- rear wing -->
      <rect x="0" y="6" width="6" height="38" rx="2" />                   <!-- front wing -->
    </g>
    <!-- cockpit + halo hint -->
    <ellipse cx="66" cy="25" rx="9" ry="6" fill="#14181d" opacity=".85" />
  </svg>
</template>
