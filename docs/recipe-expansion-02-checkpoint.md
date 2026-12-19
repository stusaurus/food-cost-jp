# Recipe library expansion 02 — 2026-12-03

Draft PR #113 only. Added 8 separately authored methods, for 116 total. This is an editorial and software verification batch, not a kitchen or taste test.

| Recipe | Distinct cooking method and pantry use |
| --- | --- |
| 韓国風のり巻き | Season pack rice, dry fillings and roll; uses pickles and dried nori. |
| コシャリ風 | Combine separately cooked grains and lentils with reduced vinegar-tomato sauce and browned onion. |
| 酸辣湯風ごはん | Rehydrate dried wood ear; set thin egg strands in a thickened broth and finish with vinegar. |
| フィデウア風 | Toast broken dry pasta and absorb the cooking liquid with frozen shrimp. |
| 白身魚とオーツのタイ風ひと口焼き | Mince fish and bind it with oats before pan-cooking thin patties. |
| オーツチャウダー | Crush potato and a portion of canned corn into the soup; use oats to thicken without roux. |
| ヨーグルトバーク | Freeze a thin sheet rather than serve a fresh yogurt bowl; use winter citrus and granola. |
| 担々風袋麺 | Make a soy-peanut broth without the bundled seasoning. Explicit peanut note; ingredients still require label checks. |

Editorial checks: quantities are scalable without changing timings proportionally; packaging governs frozen food preparation; drained corn is identified; meat, fish and egg are cooked through. Reference for handling/raw-cooked separation and thorough cooking: [厚生労働省「家庭でできる食中毒予防の６つのポイント」](https://www.mhlw.go.jp/stf/seisakunitsuite/bunya/kenkou_iryou/shokuhin/syokuchu/01_00006.html). No new nutrient approvals; total nutrients stay unavailable for these eight. Extras are unpriced. No new delivery promise or discount threshold; only approved published offers can qualify as a deal. No existing recipe or nutrition record was replaced.

Discovery and repeat-use hypothesis: turn ordinary pack rice, dry pasta, canned corn and noodles into preparations that differ in technique. This broadens meal choices and preserves the familiar saved-dish workflow. No conversion lift has been established. Existing affiliate events and their attribution remain unchanged.

The static replay uses the frozen comparison snapshot, not new seller checks. Home and deals HTML (uncompressed) are 2,402,254 and 929,138 bytes. Scale is now the next implementation constraint: prefer a first-page/static fallback plus a compact lazy catalog or collection pages rather than continuing to duplicate every recipe card.

Verification: 222 Python tests passed. Chromium and WebKit at 320/390/1440px: search and recipe count, confirmed 90g of lentils for three portions, distinguishing additional costs, saved shopping list, direct return to recipe, existing affiliate URL, and peanut disclosure in the recipe on the deals page. 390px cards reviewed. The fixed shopping-note button can cover the right edge of content as the page scrolls on narrow screens; this predates the batch and is in the next mobile pass.
