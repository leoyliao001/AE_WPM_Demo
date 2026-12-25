<template>
  <div class="welcome-page">
    <main class="welcome-scroll">
      <section class="hero-section">
        <div class="hero-copy">
          <h1 class="hero-title">WPM Pulse <span>-</span> Digital Hub</h1>
          <h2 class="hero-slogan">Right Work · Right Place · Right Ownership</h2>
          <p class="hero-description">
            From decision to delivered value, one governed lifecycle.
          </p>
          <div class="hero-actions">
            <button type="button" class="card-link" @click="go('/migration-intake')">
              Start a Migration <span aria-hidden="true">&#8594;</span>
            </button>
          </div>
        </div>
        <div class="hero-image" role="img" aria-label="Colleagues collaborating around a table" />
      </section>

      <section class="hub-section" aria-labelledby="explore-heading">
        <div class="section-heading">
          <div>
            <p class="eyebrow eyebrow--dark">Explore the hub</p>
            <h2 id="explore-heading">Everything you need, in one place.</h2>
          </div>
        </div>

        <div class="explore-carousel">
        <div class="explore-grid">
          <article
            v-for="(card, index) in exploreCards"
            :key="card.title"
            class="explore-card"
            :class="`explore-card--${card.layout}`"
            :style="{ '--card-delay': `${index * 70}ms` }"
          >
            <div class="explore-card__visual">
              <div class="explore-card__image" :style="{ backgroundImage: `url(${card.image})` }" />
              <span class="explore-card__icon"><mc-icon :icon="card.icon" size="18" /></span>
            </div>
            <div class="explore-card__body">
              <h3>{{ card.title }}</h3>
              <p>{{ card.description }}</p>
              <ul class="card-tags" :aria-label="`${card.title} topics`">
                <li v-for="tag in card.tags" :key="tag">{{ tag }}</li>
              </ul>
              <div class="card-actions" :class="{ 'card-actions--split': card.actions.length > 1 }">
                <RouterLink
                  v-for="action in card.actions.filter(({ route }) => route)"
                  :key="action.label"
                  class="card-link"
                  :to="action.route"
                >
                  {{ action.label }} <span aria-hidden="true">&#8594;</span>
                </RouterLink>
                <button
                  v-for="action in card.actions.filter(({ route }) => !route)"
                  :key="action.label"
                  type="button"
                  class="card-link card-link--unavailable"
                  disabled
                  :aria-label="`${action.label} (destination not available)`"
                >
                  {{ action.label }} <span aria-hidden="true">&#8594;</span>
                </button>
              </div>
            </div>
          </article>
        </div>
        </div>

        <div class="hub-principles" aria-label="WPM Pulse benefits">
          <article v-for="principle in hubPrinciples" :key="principle.title" class="hub-principle">
            <span class="hub-principle__icon" aria-hidden="true">
              <mc-icon :icon="principle.icon" size="20" />
            </span>
            <div class="hub-principle__copy">
              <h3>{{ principle.title }}</h3>
              <p>{{ principle.description }}</p>
            </div>
          </article>
        </div>
      </section>

    </main>
  </div>
</template>

<script setup>
import { useRouter } from 'vue-router'
import '@maersk-global/mds-components-core/mc-icon'

const router = useRouter()

const exploreCards = [
  {
    layout: 'leadership',
    title: 'Leadership Hub',
    description: 'Track portfolio health and review business cases.',
    tags: ['Portfolio health', 'Approvals'],
    actions: [
      { label: 'Migration Dashboard', route: '/migration-dashboard' },
      { label: 'Approvals', route: '/approvals' }
    ],
    icon: 'mi-chart-bars-vertical',
    image: '/c05f31e9-c833-4481-8bfa-754f8317ebcf.webp'
  },
  {
    layout: 'migration',
    title: 'Migration Hub',
    description: 'Run your Migration through every phase and tollgate.',
    tags: ['Intake', 'Project plan', 'RAID', 'Readiness'],
    actions: [{ label: 'My Migrations', route: '/project-dashboard' }],
    icon: 'mi-file-arrows-square',
    image: '/port-twilight.webp'
  },
  {
    layout: 'partners',
    title: 'Migration Success Partners Hub',
    description: 'Workspace for MSPs to guide, support and follow up on the migrations they partner on.',
    tags: ['Focal points', 'RASCI', 'Forums'],
    actions: [{ label: 'Find a Partner', route: '/migration-success-partners' }],
    icon: 'mi-users',
    image: '/ocean-freight-shipping.jpeg'
  },
]

const hubPrinciples = [
  { title: 'One lifecycle', description: 'Five phases, five tollgates, every migration type', icon: 'mi-arrow-clockwise' },
  { title: 'One governance model', description: 'Evidence over calendar: tollgates exit on proof', icon: 'mi-shield-check' },
  { title: 'One source of truth', description: 'Data captured once, reused end-to-end', icon: 'mi-database' },
  { title: 'One owner per process', description: 'Clear L3 accountability', icon: 'mi-user' },
  { title: 'One partner network', description: 'Every partner engaged at the right phase', icon: 'mi-share' },
  { title: 'One portfolio view', description: 'Live progress, risk and benefits realised', icon: 'mi-chart-bars-vertical' }
]

const go = (route) => router.push(route)
</script>

<style scoped>
/* Desktop-first, viewport-aware layout: hero / hub cards / principles share the screen,
   the cards absorb remaining height within limits, and short screens scroll instead of shrinking text. */
.welcome-page {
  --navy: #0b2b4b;
  --blue: #0077b8;
  --paper: #f3f6f8;
  --line: #dfe8ed;
  --muted: #60758a;
  --content-max: 1520px;
  --pad: clamp(20px, 2.2vw, 40px);
  background: var(--paper);
  color: #102d49;
  display: flex;
  flex: 1 1 auto;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
  width: 100%;
}
.welcome-scroll { display: flex; flex: 1 1 auto; flex-direction: column; min-height: 0; overflow-x: hidden; overflow-y: auto; }

/* Hero: background/image full-bleed, copy aligned with the centred content column */
.hero-section { background: linear-gradient(120deg, #eaf6fa 0%, #f8fcfd 50%, #edf7fa 100%); border-bottom: 1px solid var(--line); display: grid; flex: 0 0 auto; grid-template-columns: minmax(0, 1.05fr) minmax(0, 1fr); height: clamp(210px, 28vh, 360px); }
.hero-copy { align-self: center; min-width: 0; padding: clamp(18px, 3vh, 40px) var(--pad); padding-left: max(var(--pad), calc(50vw - var(--content-max) / 2 + var(--pad))); }
.hero-title { color: var(--navy); font-family: 'Maersk Headline', 'Maersk Text', sans-serif; font-size: clamp(30px, 2.4vw, 46px); font-weight: 700; line-height: 1.12; margin: 0 0 clamp(10px, 2vh, 24px); }
.hero-slogan { color: var(--blue); font-family: 'Maersk Headline', 'Maersk Text', sans-serif; font-size: clamp(17px, 1.35vw, 25px); font-weight: 700; line-height: 1.35; margin: 0 0 clamp(8px, 1.6vh, 20px); text-wrap: balance; }
.hero-description { color: var(--muted); font-size: clamp(13px, .9vw, 16px); line-height: 1.5; margin: 0; max-width: 480px; }
.hero-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: clamp(12px, 2vh, 24px); }
.hero-image { background: linear-gradient(110deg, rgba(11, 43, 75, .08), transparent 35%), url('/Collaboration-Hero.jpg') center 35% / cover; clip-path: polygon(10% 0, 100% 0, 100% 100%, 0 100%); min-width: 0; }

/* Centred content column */
.hub-section { box-sizing: border-box; display: flex; flex-direction: column; gap: clamp(10px, 1.6vh, 20px); margin: 0 auto; max-width: var(--content-max); padding: clamp(12px, 2vh, 24px) var(--pad) clamp(16px, 2.6vh, 32px); width: 100%; }
.eyebrow { color: var(--blue); font-size: 11px; font-weight: 800; letter-spacing: .14em; margin: 0; text-transform: uppercase; }
.section-heading h2 { color: var(--navy); font-size: clamp(20px, 1.5vw, 26px); letter-spacing: -.01em; line-height: 1.2; margin: 3px 0 0; }

.button, .card-link { border: 1px solid var(--navy); cursor: pointer; font: 700 clamp(12px, .8vw, 14px) 'Maersk Text', sans-serif; transition: transform .2s ease, box-shadow .2s ease; }
.card-link { align-items: center; background: var(--navy); border-radius: 999px; color: #fff; display: inline-flex; flex: 0 0 auto; justify-content: center; padding: clamp(8px, 1vh, 11px) clamp(13px, 1vw, 18px); text-decoration: none; white-space: nowrap; }
.card-link:hover { box-shadow: 0 5px 12px rgba(11, 43, 75, .16); transform: translateY(-2px); }
.card-link span { margin-left: 7px; }
.card-link--unavailable { color: #c9d4dd; cursor: not-allowed; opacity: .72; }
.card-link:focus-visible { outline: 3px solid color-mix(in srgb, var(--blue) 35%, white); outline-offset: 2px; }

/* Hub cards */
.explore-carousel { display: flex; flex: 0 0 auto; min-height: 0; min-width: 0; }
.explore-grid { display: grid; flex: 1 1 auto; gap: clamp(10px, 1vw, 16px); grid-template-columns: minmax(0, 1.05fr) minmax(0, .95fr); grid-template-rows: repeat(2, minmax(0, 1fr)); height: 320px; min-width: 0; }
.explore-card { animation: reveal .55s ease both; animation-delay: var(--card-delay); background: #fff; border: 1px solid var(--line); border-radius: 6px; box-shadow: 0 5px 14px rgba(18, 50, 75, .05); display: flex; min-height: 0; overflow: hidden; position: relative; transition: box-shadow .2s ease; }
.explore-card:hover { box-shadow: 0 12px 24px rgba(18, 50, 75, .14); }
.explore-card--migration { grid-area: 1 / 1 / 3 / 2; }
.explore-card--leadership { grid-area: 1 / 2 / 2 / 3; }
.explore-card--partners { grid-area: 2 / 2 / 3 / 3; }
.explore-card__visual, .explore-card__image { inset: 0; position: absolute; }
.explore-card__image { background-position: center; background-size: cover; }
.explore-card--leadership .explore-card__image { background-position: center 65%; }
.explore-card__icon, .card-tags { display: none; }
.explore-card__body { background: #fff; box-sizing: border-box; clip-path: polygon(0 0, 100% 0, 82% 100%, 0 100%); display: flex; flex-direction: column; justify-content: center; min-height: 0; padding: clamp(10px, 1.6vh, 20px) 22% clamp(10px, 1.6vh, 20px) clamp(16px, 1.6vw, 28px); position: relative; width: 78%; }
.explore-card--migration .explore-card__body { padding-left: clamp(22px, 2.2vw, 40px); width: 66%; }
.explore-card h3 { color: var(--navy); font-size: clamp(16px, 1.2vw, 21px); line-height: 1.2; margin: 0 0 6px; }
.explore-card--migration h3 { font-size: clamp(24px, 2vw, 36px); line-height: 1.1; margin-bottom: 8px; }
.explore-card p { color: var(--muted); font-size: clamp(12px, .82vw, 14px); line-height: 1.42; margin: 0; }
.explore-card--migration p { font-size: clamp(13px, .9vw, 16px); max-width: 92%; }
.card-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: clamp(8px, 1.4vh, 16px); }

/* Principles */
.hub-principles { display: grid; flex: 0 0 auto; gap: clamp(8px, .8vw, 14px); grid-template-columns: repeat(6, minmax(0, 1fr)); }
.hub-principle { align-items: center; background: #fff; border: 1px solid var(--line); border-radius: 10px; box-shadow: 0 3px 10px rgba(18, 50, 75, .045); box-sizing: border-box; display: flex; gap: 10px; min-height: 64px; min-width: 0; padding: 10px 12px; transition: border-color .2s ease, box-shadow .2s ease; }
.hub-principle:hover { border-color: #c9e1e9; box-shadow: 0 6px 16px rgba(18, 50, 75, .09); }
.hub-principle__icon { align-items: center; background: linear-gradient(145deg, #e6f5fa, #d9eef5); border: 1px solid #d8edf4; border-radius: 9px; color: var(--blue); display: flex; flex: 0 0 32px; height: 32px; justify-content: center; }
.hub-principle__copy { min-width: 0; }
.hub-principle h3 { color: var(--navy); font-size: clamp(12px, .78vw, 14px); line-height: 1.2; margin: 0 0 3px; }
.hub-principle p { color: var(--muted); font-size: clamp(11px, .7vw, 12.5px); line-height: 1.3; margin: 0; }

@keyframes reveal { from { opacity: 0; } to { opacity: 1; } }

/* One-screen mode: only when the viewport is tall enough to keep text readable */
@media (min-width: 821px) and (min-height: 700px) {
  .hub-section { flex: 1 1 auto; justify-content: center; min-height: 0; }
  .explore-carousel { flex: 1 1 auto; max-height: 540px; min-height: 260px; }
  .explore-grid { height: auto; }
}
@media (min-width: 821px) and (max-width: 1279px) { .hub-principles { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
@media (max-width: 820px) {
  .hero-section { grid-template-columns: 1fr; height: auto; }
  .hero-copy { padding: 32px 24px; }
  .hero-image { clip-path: none; min-height: 200px; }
  .explore-grid { grid-template-columns: 1fr; grid-template-rows: none; height: auto; }
  .explore-card { min-height: 180px; }
  .explore-card--migration, .explore-card--leadership, .explore-card--partners { grid-area: auto; }
  .hub-principles { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (prefers-reduced-motion: reduce) { .explore-card { animation: none; } .card-link:hover { transform: none; } }
</style>
