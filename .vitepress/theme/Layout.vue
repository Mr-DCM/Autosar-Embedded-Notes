<script setup lang="ts">
import DefaultTheme from 'vitepress/theme'
import PagefindSearch from './components/PagefindSearch.vue'

const { Layout } = DefaultTheme
</script>

<template>
  <Layout>
    <template #nav-bar-content-before>
      <PagefindSearch />
    </template>
  </Layout>
</template>
