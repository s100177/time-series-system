<template>
  <section class="section-card">
    <div class="section-card__header">
      <div>
        <p class="section-card__eyebrow">{{ eyebrow }}</p>
        <h3>{{ title }}</h3>
      </div>
      <slot name="extra" />
    </div>
    <div class="section-card__body">
      <slot />
    </div>
  </section>
</template>

<script setup lang="ts">
defineProps<{
  title: string
  eyebrow: string
}>()
</script>
