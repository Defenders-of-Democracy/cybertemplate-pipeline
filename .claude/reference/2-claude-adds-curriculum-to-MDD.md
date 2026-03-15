# Curriculum & Content Management System for MDD

## Context

MDD has educational content scattered across pages (how-to-defend, onboard/quests, admin quest management) but no structured curriculum system. The cybertemplate repo demonstrates a content backbone pattern — evidence organized by hypothesis tracks, admin CRUD panels, and metadata-rich content items. We'll adapt this pattern into a **learning curriculum system** for MDD: structured tracks, modules, lessons with block-based content, admin management, and learner progress — all P2P via GUN.js, no backend needed.

**Goal:** Make decentralized web3 technologies accessible to grassroots community organizers through structured, multi-style learning paths that integrate with existing MDD tools.

---

## Files to Create

| File | Purpose |
|------|---------|
| `src/app/core/models/curriculum.interfaces.ts` | All TypeScript interfaces |
| `src/app/core/data/seed-curriculum.ts` | 5 tracks with starter modules/lessons |
| `src/app/core/services/curriculum.service.ts` | CRUD, progress tracking, GUN sync |
| `src/app/pages/curriculum/curriculum.component.ts` | Track browser (learner-facing) |
| `src/app/pages/curriculum/lesson-viewer.component.ts` | Lesson rendering with block types |

## Files to Modify

| File | Change |
|------|--------|
| `src/app/core/services/gun.service.ts:52-61` | Add `CURRICULUM: 'guardian-curriculum-v1'` to `GUN_NS`; add 6 methods for curriculum/progress read/write |
| `src/app/services/game.service.ts:73` | Add `awardCurriculumXP()` method + curriculum milestone badges |
| `src/app/pages/admin-registry/admin-registry.component.ts:704-711` | Add `{ id: 'curriculum', label: 'CURRICULUM' }` to TABS; add curriculum admin template block |
| `src/app/app.routes.ts` | Add `curriculum` and `curriculum/:trackId/:moduleSlug/:lessonId` routes |
| `src/app/shared/navbar.component.ts` | Add LEARN link to main nav group |

---

## Data Models

```typescript
// curriculum.interfaces.ts

type TrackId = 'community-resilience' | 'digital-self-defense' | 'decentralized-infra' | 'civic-action' | 'builder';
type Difficulty = 'beginner' | 'intermediate' | 'advanced';
type LearningStyle = 'reading' | 'video' | 'hands-on' | 'group';
type ContentBlockType = 'text' | 'callout' | 'video-ref' | 'code' | 'checklist' | 'group-activity' | 'exercise';

interface LearningTrack {
  id: TrackId; title: string; subtitle: string; icon: string;
  color: string; description: string; moduleIds: string[];
}

interface ContentModule {
  id: string; trackId: TrackId; title: string; slug: string;
  difficulty: Difficulty; estimatedMinutes: number;
  prerequisites: string[]; learningStyles: LearningStyle[];
  status: 'draft' | 'published'; xpReward: number;
  linkedTool: string | null; linkedQuestId: string | null;
  lessonIds: string[]; tags: string[];
  createdAt: number; updatedAt: number; author: string;
}

interface Lesson {
  id: string; moduleId: string; order: number; title: string;
  status: 'draft' | 'published';
  blocks: ContentBlock[];
  threatModel: { protectsAgainst: string[]; doesNotProtect: string[];
                 assumptions: string[] } | null;
  xpReward: number;
}

interface ContentBlock {
  type: ContentBlockType; order: number;
  heading?: string; body: string;
  style?: LearningStyle;
  metadata?: Record<string, string>; // videoUrl, toolRoute, etc.
}

interface LearnerProgress {
  completedLessons: Record<string, number>;  // lessonId -> timestamp
  completedModules: Record<string, number>;
  trackProgress: Record<TrackId, number>;    // 0-100
  totalCurriculumXp: number;
  preferredStyles: LearningStyle[];
}
```

---

## 5 Learning Tracks (seed data)

| Track | Icon | Focus | Starter Modules |
|-------|------|-------|-----------------|
| **Community Resilience** | `🤝` | Mutual aid, emergency prep, off-grid comms | Mutual Aid Networks 101, Emergency Comm Plans |
| **Digital Self-Defense** | `🛡` | Encryption, privacy, surveillance countermeasures | Threat Modeling Basics, Secure Communications |
| **Decentralized Infrastructure** | `🌐` | IPFS, mesh networks, P2P protocols | IPFS Basics (links quest A1), Pin Your First File (links A2), Mesh Networking |
| **Civic Action** | `⚖` | Voting, transparency, accountability | Witness & Timestamp (links A3), Anonymous Voting (links semaphore) |
| **Builder** | `⚡` | Hardware, circuit design, deployment | LoRa Node Design (links H1), Circuit Lab Basics (links circuit page) |

Each starter module has 3-5 lessons. Seed content migrates/expands existing content from `how-to-defend.component.ts` and `DEFAULT_QUESTS` in admin-registry.

---

## GUN.js Namespace

Add to `GUN_NS`: `CURRICULUM: 'guardian-curriculum-v1'`

```
guardian-curriculum-v1/
  modules/{moduleId}                      — Module metadata (JSON)
  modules/{moduleId}/lessons/{lessonId}   — Lesson content (JSON)
  progress/{codename}/lessons/{lessonId}  — Completion timestamp
  progress/{codename}/summary             — Aggregate progress
```

New GunService methods (follow existing pattern at lines 114-139):
- `getCurriculumModules$()` — map().on() over modules
- `putCurriculumModule(id, data)` — write module
- `getCurriculumLesson$(moduleId, lessonId)` — get single lesson
- `putCurriculumLesson(moduleId, lessonId, data)` — write lesson
- `getLearnerProgress$(codename)` — map().on() over progress
- `putLearnerProgress(codename, key, data)` — write progress

---

## Curriculum Browser Page (`/curriculum`)

Layout inspired by onboard component (stats bar + card grid):
- **Stats bar**: Modules completed / Total | Current rank | Curriculum XP
- **Track cards** (5 cards in responsive grid): icon, title, subtitle, progress %, module count, difficulty range, START/CONTINUE button
- **Recommended Next** section: topological sort on prerequisites, filter completed
- **Learning Style filter**: toggle reading/video/hands-on/group to filter visible modules
- **Module detail view**: inline expand or sub-route showing lessons list, metadata, prerequisites
- **Lesson viewer**: renders ContentBlock[] in order with type-specific styling

### Block Rendering

| Block Type | Rendering |
|------------|-----------|
| `text` | Paragraph with optional heading, white bold text |
| `callout` | Amber left-border box (like threat model cards in how-to-defend) |
| `video-ref` | Link card with play icon + duration (no embed, works offline) |
| `code` | Monospace pre block with slate-800 bg |
| `checklist` | Interactive checkboxes, state saved locally |
| `group-activity` | Distinct card with people icon, group exercise instructions |
| `exercise` | Step-by-step instructions + "LAUNCH TOOL" button linking to MDD route |

---

## Admin Curriculum Tab

Add 7th tab to admin-registry TABS array at line 704. Template block follows existing pattern (`@if (activeTab() === 'curriculum')`).

### Admin Sub-views (toggled by internal signal):
1. **Track Overview** — 5 tracks, module counts per track, published/draft counts
2. **Module List** — Table of all modules with status badges, edit/delete buttons
3. **Module Editor** — Form: title, track dropdown, difficulty, estimated time, prerequisites multi-select, linked tool, linked quest, XP reward, tags. Uses `FormsModule` + `[(ngModel)]` (matching existing admin pattern)
4. **Lesson Editor** — Block-based: add/remove/reorder content blocks. Each block is a form section (type dropdown, heading, body textarea, metadata fields). Threat model section (protects/doesn't protect lists). Exercise section (tool route, verification, steps)
5. **Preview** — Renders module/lesson exactly as learner sees it
6. **Publish** — Toggle draft/published per module, bulk publish track

---

## Integration Points

| System | Integration |
|--------|-------------|
| **Quests** | Modules with `linkedQuestId` auto-complete the quest when module is done (and vice versa) |
| **Game XP** | `game.service.awardCurriculumXP(lessonId, xp)` on lesson completion. New badges: FIRST_LESSON, TRACK_STARTER, CURRICULUM_SCHOLAR, POLYMATH |
| **Circuit Lab** | Builder track exercises link to `/circuit` with session params |
| **IPFS** | Curriculum JSON exportable + pinnable via existing IPFS mirror |
| **GUN P2P** | Content distributed across peers; progress syncs cross-device |
| **Navbar** | LEARN link added to main group in navbar component |

---

## Implementation Order

### Phase 1: Foundation
1. `curriculum.interfaces.ts` — all types
2. `seed-curriculum.ts` — 5 tracks, ~12 modules, ~40 lessons with real content
3. Add CURRICULUM namespace to `gun.service.ts` + 6 methods
4. `curriculum.service.ts` — load seed + GUN overlay, progress tracking, XP integration

### Phase 2: Learner Experience
5. `curriculum.component.ts` — track browser + module detail + lesson viewer (single routed component with view state signals)
6. Add routes to `app.routes.ts`
7. Add LEARN to `navbar.component.ts`
8. Wire `game.service.ts` — curriculum XP + milestone badges

### Phase 3: Admin
9. Add CURRICULUM tab to `admin-registry.component.ts` — module CRUD + lesson block editor + preview + publish
10. Wire GUN write methods for admin content creation

### Phase 4: Polish
11. Quest bidirectional sync
12. Recommended-next algorithm
13. Learning style filter
14. IPFS export for curriculum pinning

---

## Verification

1. `npx ng build` — zero errors
2. Navigate to `/curriculum` — see 5 track cards with progress rings
3. Click a track — see modules with difficulty badges and prerequisites
4. Open a lesson — see content blocks rendered by type, threat model, exercise with tool link
5. Complete a lesson — XP awarded, progress updates, quest satisfied if linked
6. Admin panel → CURRICULUM tab — create module, add lessons with blocks, preview, publish
7. Open in mobile viewport — responsive cards, hamburger nav shows LEARN link
8. Check GUN sync — open in two browsers, create content in admin, see it appear in learner view
