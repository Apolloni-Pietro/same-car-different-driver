<script setup>
import { onMounted } from 'vue'
import { store, init } from './store.js'
import HeaderBar from './components/HeaderBar.vue'
import Sidebar from './components/Sidebar.vue'
import DetailPage from './pages/DetailPage.vue'
import RecapPage from './pages/RecapPage.vue'
import CircuitStatsStrip from './components/CircuitStatsStrip.vue'

onMounted(init)
</script>

<template>
  <div class="app" v-if="store.index">
    <HeaderBar class="header" />
    <Sidebar class="sidebar" />
    <main class="main">
      <p v-if="store.error" class="hint">Failed to load data: {{ store.error }}</p>
      <DetailPage v-else-if="store.page === 'R'" />
      <RecapPage v-else />
      <CircuitStatsStrip />
    </main>
  </div>
  <p v-else class="hint" style="padding: 2rem">Loading index…</p>
</template>
