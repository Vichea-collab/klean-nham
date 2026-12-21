# Phnom Penh listing audit · 20 December 2026

The audit screened all **14,441 searchable listings** in the original `data/restaurants.csv`. That snapshot contained **14,541 rows**, including 100 PandaSend courier listings already filtered by the app. The shortlist contains **551 distinct searchable listings** with one or more findings.

## Cleanup applied

The cleanup removed **239 listings** from `data/restaurants.csv`. A fresh app startup loads **14,202 searchable places** from a CSV with **14,302 rows**. The [removal log](removed_listings.csv) records each removed ID, the evidence, and the surviving ID when a duplicate was consolidated. The figures in the audit below describe the dataset before cleanup.

| Reason | Removed rows |
| --- | ---: |
| Outside Phnom Penh | 210 |
| Permanently closed | 10 |
| Closed after follow-up review | 6 |
| Clearly unrelated business | 8 |
| Extra row for a verified duplicate | 5 |

The location decisions used Foodpanda addresses and coordinates, the OpenStreetMap boundary, and Cambodia's Gazetteer boundary. Foodpanda's Ta Khmau city directory corroborates the Veayo listing close to the border. Both maps place the Cambana Street 60 pin inside the municipality, and directories disagree on the locality, so its listing is still searchable. [OpenStreetMap relation](https://www.openstreetmap.org/relation/2199033) · [Gazetteer boundary](https://services9.arcgis.com/F5Pb1rHklJazt67C/ArcGIS/rest/services/Gazetteer/FeatureServer/7) · [Veayo in Foodpanda's Ta Khmau directory](https://www.foodpanda.com.kh/en/city/ta-khmau?page=3) · [Cambana on Foodpanda](https://www.foodpanda.com.kh/en/restaurant/v38j/cambana-restaurant-st-60-v38j) · [Cambana on Tripadvisor](https://www.tripadvisor.in/Restaurant_Review-g293940-d34561392-Reviews-Cambana_ST_60-Phnom_Penh.html)

Eight verified duplicate pairs were resolved. The closed FCC, Joma Toul Kork, and ARTillery pairs account for six of the closure removals. One listing survived for each of the other five pairs. Pizza Factory's surviving listing represents delivery and takeaway, which the operator still advertises. The retained Brown Raintree entry uses the branch's verified hours and delivery links. [Pizza Factory operator listing](https://www.cambodiabagels.com/our-others-brands) · [Brown Raintree hours](https://www.browncoffee.com.kh/page/Location/420161422856602542i0c0s0t2/33) · [Brown Raintree Foodpanda](https://www.foodpanda.com.kh/en/restaurant/v5uj/brown-raintree-roastery)

The full pre-cleanup CSV and all removed rows are in the local backup directory `.backups/restaurant-audit-cleanup-2026-12-20_151628/`.

## Audit findings

| Finding | Count | What the evidence supports |
| --- | ---: | --- |
| Verified duplicate pairs | 8 pairs | A branch-specific source corroborates that the rows represent the same venue or former venue. |
| High-confidence duplicate pairs | 11 pairs | A distinctive matched name plus very close coordinates or shared location and contact evidence. |
| Possible duplicate pairs | 111 pairs | Name, location, or contact overlap warrants a branch check. A shared link can also reflect a move or multiple branches. |
| Permanently closed | 10 rows | A source explicitly reports permanent closure for the matched listing or location. |
| Reported closed | 8 rows | A source reports closure of the matched venue. The evidence varies by row. |
| Former listing at mapped pin | 1 row | The latest map tags identify a different occupant at the pin. |
| Historical closure or uncertain closure signal | 16 rows | 12 matches to historical Foursquare closure records and four signals with uncertain branch identity or vacancy. |
| Other businesses | 11 rows | Examples include a hair salon, a gas station, and a discount marketing service. |
| Unclear or conflicting business type | 51 rows | Source categories or business names merit review. |
| Foodpanda city differs from Phnom Penh | 211 rows | The vendor page supplies a different locality. This is a separate location finding. |

Closure and category figures count **rows**. Duplicate figures count **pairs**, which can share a row. For example, each of the two catalogue entries for the closed FCC on Sisowath Quay appears in the closure count. [FCC listing](https://www.atlasobscura.com/things-to-do/phnom-penh-cambodia/restaurants)

## Files

- [Flagged listings](flagged_listings.csv) contains all 551 rows with a finding, ordered by priority.
- [Duplicate pairs](duplicate_pairs.csv) contains the 130 pairs, with both IDs, names, distance when available, and the matching evidence.
- [All listings](listings.csv) contains the audit outcome for every original CSV row. The `audit_scope` column shows which rows the app searches.

## How the checks worked

- Duplicate screening compared normalized Khmer and English names, nearby coordinates, and available links, addresses, and phone numbers. Coordinate comparisons used a search radius of 220 m. Repeated map pins, branch numbers, and generic names were treated cautiously. There were 942 searchable rows with missing coordinates and 282 with a map pin shared by more than three listings. The `none_flagged` label means the screening found no duplicate candidate.
- The type check found 6,275 restaurants or prepared-food eateries, 5,404 other food or drink venues such as cafés, bakeries, drink shops and bars, and 2,700 food listings whose precise type was unclear. The remaining 62 rows are the other businesses and unclear or conflicting business types in the table.
- The December Overture extract matched 9,620 rows by their full source IDs. Current OpenStreetMap data covered all 1,575 searchable listings keyed to an OpenStreetMap object. Closure checks also used named venues in the February 2025 Foursquare snapshot, the project's cached Foodpanda details, and operator or directory pages for selected places. [Overture December release](https://docs.overturemaps.org/blog/2026/12/16/release-notes/) · [OpenStreetMap data and attribution](https://www.openstreetmap.org/copyright) · [Foursquare snapshot](https://source.coop/fused/fsq-os-places/2025-02-06/places/67.parquet) · [Foursquare field definitions](https://docs.foursquare.com/data-products/docs/places-os-data-schema)
- The operating status of **14,383 searchable rows is unknown** from the evidence available. A separate 23 have an explicit indication of operation. Missing map or delivery records, routine opening hours and historical delivery menus are insufficient to establish a closure. The results reflect source coverage on the audit date. [Overture operating status definition](https://docs.overturemaps.org/schema/reference/places/place/)

Audited `data/restaurants.csv` SHA-256 `87ac2867efd1fa3afee9bf2939573dd0538be1fe7839953c1ce16c57693fe03d`.
