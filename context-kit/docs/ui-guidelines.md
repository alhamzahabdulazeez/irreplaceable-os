# UI/UX & RTL Engineering Guidelines (`docs/ui-guidelines.md`) — Atlas Commerce

> **Read before building or modifying any screen or UI component.**
> Every screen delivered by a human or coding agent must satisfy all five sections below.

---

## 1. Visual Hierarchy & `60-30-10` Color System

- **Primary CTA Discipline:** Strictly **one** high-contrast Primary CTA button per screen. Secondary actions use neutral/outlined styles.
- **`60-30-10` Color Allocation:**
  - **60% Neutral Canvas:** `#F8FAFC` page background for calm, high-legibility workspaces.
  - **30% Surface & High-Contrast Text:** `#FFFFFF` cards with `#E2E8F0` borders and `#0F172A` primary text (`#475569` muted labels).
  - **10% Brand Accent:** `#0F766E` (Deep Emerald) exclusively for the Primary CTA, active navigation indicators, and focus rings.
- **Spacing & Consistency:** Strict `4px` / `8px` spacing scale (`p-4`, `p-6`, `gap-6`), `rounded-lg` radius across inputs/cards/buttons, and outer section spacing always larger than inner element spacing.
- **Typography:** `IBM Plex Sans Arabic` (`400` body, `600` subheadings, `700` headings); `JetBrains Mono` (`tabular-nums`) for codes, SKUs, and numeric columns.

---

## 2. Arabic RTL & BiDi Isolation Rules

1. **Root Declaration:** Always set `<html lang="ar" dir="rtl">`.
2. **CSS Logical Properties Only:**
   - **Forbidden:** `ml-*`, `mr-*`, `pl-*`, `pr-*`, `left-*`, `right-*`, `text-left`, `text-right`, `border-l-*`, `border-r-*`.
   - **Required:** `ms-*`, `me-*`, `ps-*`, `pe-*`, `start-*`, `end-*`, `text-start`, `text-end`, `border-s-*`, `border-e-*` (or native CSS `margin-inline-start`, `padding-inline-end`, `text-align: start`).
3. **Mandatory BiDi Isolation (`dir="ltr"` + `unicode-bidi: isolate`):**
   - Wrap every phone number (`+964 770 ...`), email address, ISO date (`2027-03-18`), invoice number (`INV-2027-0041`), SKU/barcode, currency code, and signed negative discount (`-5,000 IQD`) inside an isolated LTR span so punctuation never flips.
4. **Directional vs. Non-Directional Icons:**
   - Flip directional arrows (back/next, chevron, drawer toggle) in `RTL`.
   - Never flip clocks, checkmarks, search magnifying glasses, or trash icons.

---

## 3. Five Mandatory UI States (Acceptance Gate)

No data screen or component may be merged unless all **5 UI states** are implemented and verified:

| # | State | Mandatory Behavior |
| :---: | :--- | :--- |
| 1 | **Ideal** | Clean visual hierarchy, `tabular-nums` alignment, crisp spacing, responsive `Mobile-First` grid. |
| 2 | **Empty** | Calm icon + clear Arabic explanation of what belongs here + direct Primary CTA to create the first record (never a blank empty table). |
| 3 | **Loading** | Layout-matched `Skeleton Loaders` for data views; disable submit buttons immediately with inline spinner during mutations to prevent duplicate submissions. |
| 4 | **Error** | Plain Arabic explanation of what happened + actionable `إعادة المحاولة` (Retry) button. Never expose raw HTTP `500` payloads or stack traces. |
| 5 | **Overflow** | Apply `truncate` / `line-clamp` on long product/customer names and provide a clean fallback placeholder for missing or broken images. |

---

## 4. Screen Review Checklist (Run Before Commit)

- [ ] Zero physical CSS directional properties (`ml-`, `mr-`, `text-left`, `text-right`).
- [ ] All phone numbers, SKUs, dates, and signed prices render with `dir="ltr"` and `unicode-bidi: isolate`.
- [ ] Exactly one Primary CTA visible above the fold; `60-30-10` palette respected.
- [ ] All 5 states (`Ideal`, `Empty`, `Loading`, `Error`, `Overflow`) manually or automatically verified.
- [ ] Form submission button disables on click and sends a unique `Idempotency-Key` for financial actions.
