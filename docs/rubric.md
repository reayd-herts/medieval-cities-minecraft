# Assignment 12.3: Final Report, Selective Project (rubric and instructions)

Transcribed from `assignment_12.3.pdf` (Canvas, 7WCM2001, downloaded 17 December 2026). The PDF is the authority; this file is a working copy.

- **Due:** 15 January 2027, 15:00 UK time. Late: minus 10 grade points per day or part day, for up to five days.
- **Worth:** 40 points (60% of the module).
- **Graded on:** how well the project is *reported*, not whether it succeeded.
- **AI tools:** "the student is expressly permitted to use AI tools in the creation of content for their work and to proofread their work".
- **Individual write-up.** Shared code is allowed; the text must be the student's own. Turnitin is used.
- **Format:** a PDF with **exactly 6 pages**. Every page except the title page starts with its section name as a title. Labelled paragraphs must be separate paragraphs, and the evidence for each criterion must be in the paragraph with the right label.
- **Marking rules:** criteria joined by "and" must all be met. A higher band needs everything in the bands below it. In the general-quality rows, "mastery" earns about 75% of the points; full marks need the report to exceed expectations.

## The six pages

| Page | Title | Must contain |
|---|---|---|
| 1 | (title page) | A title for the report, e.g. "Final Project Report - A bug's life"; the project name |
| 2 | **Summary** | Paragraph starting **"Project Aim:"**: (A) the framework, (B) the problem or feature, and why it matters (its positive impact), (C) a measurable success criterion, ideally the one with data on page 5. Paragraph starting **"Approach:"**: at least one main technique: its mechanism (how it works), how it was applied here, why it was chosen, how it compares to an alternative |
| 3 | **Related Work** | A citation of **one** source with at least 2 of: title, author(s), weblink. Paragraph **"Summary of Source:"** (at least 5 sentences). Paragraph **"Relation to Project"**: (A) what from the source changed the project, (B) what was taken directly and what was adapted, and how. Paragraph **"Source Critique:"**: (A) a clear recommendation whether someone with a similar project should use it, (B) the reason, (C) its limitations |
| 4 | **Illustrative Figure** | A figure (screenshot, drawing, illustration; **not a graph**) of a core aspect of *this* project, not a generic picture of the framework. A caption below it: what we see, and what we learn from it |
| 5 | **Data Analysis** | A figure with a graph (line, scatter, bar or similar; **no pie charts**; **axes labelled**) of data logged from the project. Paragraph **"Analysis:"** of **at least 10 sentences**: (A) what data is shown, (B) why it matters for the project, (C) a comparison (A/B, before/after, or against a baseline), (D) whether it supports or contradicts a stated hypothesis. Must acknowledge a limitation of the data |
| 6 | **Conclusion** | Paragraph starting **"Conclusion:"**: (A) whether the success criterion was met, citing evidence from the report, (B) shortcomings, each with a clear plan of action, (C) one actionable recommendation for someone doing a similar project |

## Rubric (40 points)

| Criterion | Pts | Full marks requires |
|---|---|---|
| General structure | 1 | Exactly 6 pages; every page after the first titled with its section; separate paragraphs for each scored item; the title page has the project name |
| Summary: Project Aim, problem and framework | 2 | Names the framework, states the problem clearly, **and motivates its significance** (what positive impact solving it has). 1 pt: framework and problem only |
| Summary: Project Aim, success criterion | 3 | Measurable, specific, **and the same criterion evaluated with data on the Data Analysis page** (cross-checked against page 5). 2: measurable and specific. 1: vague |
| Summary: Approach | 3 | Explains the technique's mechanism and how it was applied in this project, **and why it was chosen over at least one plausible alternative**. 2: mechanism and application. 1: general description. 0: names only |
| Related Work: source | 1 | Citation with at least 2 of: title, author(s), weblink |
| Related Work: Summary of Source | 1 | At least 5 sentences, starting "Summary of Source:" |
| Related Work: Relation to Project | 2 | States what was taken and what changed, **and distinguishes what was used directly from what was adapted, and how** |
| Related Work: Source Critique | 2 | Recommendation with a reason that names a **specific, accurate limitation** (e.g. tested on a different domain, outdated benchmark, unstated assumption), not a generic hedge such as "could be more detailed" |
| Illustrative Figure: figure | 2 | Illustrates a core aspect of the project; related to the project, not just a picture of the framework |
| Illustrative Figure: caption | 2 | Below the figure; says what we see **and** what we learn from it, or what it illustrates |
| Data Analysis: graph | 1 | A plot of quantitative data logged from the project; line, scatter, bar or similar; axes labelled |
| Data Analysis: Analysis | 3 | Describes the data and its relevance; makes an **explicit comparison** (baseline vs result, A vs B, before vs after); **states a hypothesis or expectation before the comparison and says whether the data supports or contradicts it** |
| Data Analysis: rigour | 1 | Acknowledges at least one limitation of the data (sample size, noise, confound, single run) **and discusses how it affects confidence in the conclusion** |
| Conclusion: verdict | 2 | States whether the project succeeded, **justified by specific evidence from this report** |
| Conclusion: shortcoming and future work | 2 | A shortcoming specific to this project **with a clear plan of action**, not just "look at this more" |
| Conclusion: recommendation | 2 | Specific enough that it would not apply verbatim to another project in the same framework: tied to something that actually happened in this project |
| General quality: coherence | 3 | Aim, Approach, Data Analysis and Conclusion form one continuous argument: the success criterion, the technique, the data and the conclusion visibly refer to one another |
| General quality: technical understanding | 3 | Approach and Related Work show *why* the technique works and its limitations, not only *that* it was used |
| General quality: analytical honesty | 2 | Acknowledges inconvenient results, ambiguous data or partial failure; the Source Critique and the recommendation reflect independent judgement, not conventional wisdom |
| General quality: originality | 2 | The problem and approach show originality and creativity, not the obvious next step or the obvious solution |

Total: 1 + 2 + 3 + 3 + 1 + 1 + 2 + 2 + 2 + 2 + 1 + 3 + 1 + 2 + 2 + 2 + 3 + 3 + 2 + 2 = **40**.

## What this means for the project

- **One headline criterion.** The success criterion on page 2 must be the thing graphed on page 5 and judged on page 6. Secondary criteria may be listed, but one must carry the argument from aim to conclusion.
- **Plan the data now.** Page 5 needs logged data with a baseline and a hypothesis stated in advance. The code must log it: for example, fitness per generation for the evolved settings against the starting settings, or likeness scores for the unseen test city.
- **Honesty is marked.** Partial failure, reported clearly, scores; spin does not.
- **One source carries Related Work.** It must be one the project actually used and adapted.
