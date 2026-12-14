# Human Screening Rules for Heart and Cerebrovascular News

Updated 2026-11-19. The recorded Feishu snapshot contained 343 articles: 199 explicit human decisions, including 75 accepted and 124 rejected, plus 139 pending and five blank states. Since the 2026-11-12 snapshot, 12 accepted articles were rejected as too old. This historical snapshot does not override later human decisions.

## Sources and factual boundaries

- Retain the actual WeChat publisher, original publication date, stable article URL, and a short excerpt. If the original cannot be opened, report that limitation. A matching website story does not prove that the WeChat original was reviewed.
- Prefer specific cases involving myocardial infarction, cardiac arrest, sudden death, myocardial injury, or arrhythmia, especially during or after exercise, in younger people, or where warning signs were missed. Report only disclosed facts. Sudden death and cardiac arrest do not establish a myocardial-infarction diagnosis.
- Stories need concrete information: age, setting, warning signs, risk indicators, or relevant examinations. Merely stating that an article concerns heart health is insufficient.
- Keep one version per event, favoring an attributable and sufficiently complete source. Do not reintroduce a human-rejected story under a different publisher or headline.

## Timeliness and incremental search

- Temporarily exclude originals published before 2026-09-01 from new selections and issue assignments. Later originals remain subject to normal editorial review.
- Prefer the publication date shown in the original and separately record the actual event date. Republishing, linking, or retitling old coverage does not make the event new.
- Resume incremental searches from the last recorded cutoff through the execution date. Overlap the boundary date if necessary and deduplicate by stable original identity and event.
- Historical public-index candidates use pending review. The current desktop workflow collects originals published on or after 2026-11-01, reviews them in WeChat, and appends eligible records as automatic selections. Preserve existing human states, reasons, and issue assignments.

## Editorial preferences confirmed on 2026-11-12

1. Lower the priority of rescue-success praise, exemplary-clinician stories, institutional celebration, and general good-deed coverage. Mentioning an AED or rescue does not by itself disqualify a concrete medical case. Preserve cases already accepted by a human editor.
2. Lower the priority of stroke, cerebral infarction, brain hemorrhage, ocular stroke, and general brain-aging stories relative to heart-health cases. Existing accepted stroke cases remain valid; this is a priority preference, not a permanent category ban.
3. Treat uncomplicated hypertension and blood-pressure advice as supporting topics that should not displace the myocardial-infarction or sudden-death focus. A heart-centered case remains eligible when hypertension is merely a risk factor. The user's later instructions continue to allow relevant blood-pressure topics.
4. Lower the priority of specialist postoperative medication, rehabilitation experiments, fibrosis, and similar clinical detail. Research coverage needs a meaningful point understandable to ordinary readers, rather than a journal name alone.
5. Preserve specific examples of vague, unengaging, or irrelevant coverage without generalizing those judgments to all diet, exercise, hydration, seasonal, or lipid stories. Existing accepted hydration, diet, foot-bath, and sleep-related articles are positive examples.
6. Missing or inaccessible original links are source-availability problems, not evidence against the health topic. Try to recover the original, report unresolved access, and preserve human rejection until an editor changes it.
7. Distinguish event date, publication date, and statistical reference year. Do not present expired seasonal coverage, republished events, or old statistics as current. Routine candidates should preferably be within seven days and normally within two months; explicitly authorized historical collection keeps its own boundaries and checkpoints.

## Additional lower-priority material

- Stents, specialist intervention choices, imaging-modality comparisons, or other technical treatment decisions.
- Potassium deficiency or low-sodium salt as the main product hook; unrelated product advertisements; anti-fraud rumor coverage; hospital event notices, awards, procurement, first-procedure publicity, or free-clinic announcements.
- Legal compensation, family disputes, or sensational emergency-room behavior without a substantial heart-health point.
- Pulmonary embolism, intestinal disease, diabetes, and other noncardiac main topics. A reference to a clot or sudden death does not establish myocardial infarction. Explicit human acceptance takes priority over general down-ranking.
- Prefer national and Guangdong/Shenzhen population statistics. A specific case from another region may still convey a broadly relevant warning; location is not an automatic exclusion.

## Human decisions and interpretation

- Read the latest labels and reasons on every run. Pending and blank states are not rejections. Do not invent a missing reason.
- If the same normalized title has conflicting human labels, record the conflict and remain neutral rather than choosing one label.
- A rejected record whose note suggests a product pairing remains rejected. A positive note does not authorize changing its state or creating a new negative topic rule.
- An accepted record with a critical note remains accepted. Do not invert its state based on the note alone.
- Product-pairing notes are editorial preferences, not medical evidence. Do not distort studies, remove material risks, or promise that a device prevents sudden death, myocardial infarction, or stroke.
- Product matching and news screening are separate decisions. The user's four-product catalog does not automatically attach a product to every candidate.

## Programmatic and manual review

`feedback_profile` in `src/condenseit/services/review_policy.py` reconstructs explicit decisions on every run. An exact accepted title adds 8; a rejected title subtracts 8; conflicting labels contribute zero. Topic preferences activated by actual reasons each subtract 4 and affect ranking only. Rescue-success, cerebrovascular-main-topic, hypertension-only, and specialist-follow-up preferences apply to the headline, not incidental body mentions. Explicit human decisions take priority.

Source-language matching terms are represented with ASCII Unicode escapes so exact runtime behavior is preserved without non-English source characters. Timeliness, link availability, and editorial quality still require actual dates, readable sources, and case-specific judgment. Feedback synchronization is an explainable local profile and scoring process, not model fine-tuning. A historical snapshot must never overwrite later human changes.
