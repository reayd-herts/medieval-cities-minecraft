# Related work: language models in evolutionary search, content generation and judging

Literature search for *Procedurally Generated Medieval Cities in Minecraft* (7WCM2001).
Searched and checked on 17 December 2026. Each paper's arXiv, DOI record or listing page was opened on that date;
where a publisher page refused automated access, the page actually opened is named. Secondary links marked
"(not opened)" were taken from search results. Full text was read for QDAIF, LMX, T2BM, Creative Agents and
Chiquier et al.; for the other papers, method details come from the abstract page and search results, not the full text.

The project's AI pipeline has four parts that this search covers:

- **Variation.** A large language model (LLM) proposes mutations and crossovers of the numeric style settings (the genome).
- **Fitness.** A judging panel of program measures plus vision-language model (VLM) judges that score renders on the four GDMC criteria and on likeness to photographs; a person checks every few generations.
- **Content generation in Minecraft.** Streets, plots and houses built by rules and least-cost search.
- **Style of a real place.** Barcelona and Florence for development, Split held out.

## Summary table

| # | Paper | Year | Venue | Group | Use in this project |
|---|---|---|---|---|---|
| A1 | Quality-Diversity through AI Feedback (Bradley et al.) | 2024 | ICLR 2024 | A, C | **Recommended.** The whole loop: LLM variation, AI judge as fitness, human agreement check |
| A2 | Language Model Crossover (Meyerson et al.) | 2024 | ACM TELO 4(4) | A | Prompt format for crossover of several parents |
| A3 | Evolution through Large Models (Lehman et al.) | 2022 | arXiv | A | LLM as mutation operator; MAP-Elites archive |
| A4 | Large Language Models as Optimizers, OPRO (Yang et al.) | 2024 | ICLR 2024 | A | Put past genomes *and their scores* in the prompt |
| A5 | EvoPrompt (Guo et al.) | 2024 | ICLR 2024 | A | Two-step GA instruction: cross over, then mutate |
| A6 | Mathematical discoveries from program search, FunSearch (Romera-Paredes et al.) | 2024 | Nature 625 | A | Island model to keep the population diverse |
| A7 | Evolving Interpretable Visual Classifiers with LLMs (Chiquier et al.) | 2024 | ECCV 2024 | A, C | LLM mutation with a vision-language model as fitness |
| B1 | 3D Building Generation in Minecraft via LLMs, T2BM (Hu et al.) | 2024 | IEEE CoG 2024 | B | JSON interlayer plus repair before placing blocks with GDPC |
| B2 | Word2Minecraft (Huang et al.) | 2025 | arXiv | B | LLM plans a Minecraft level from a story; human aesthetic ratings |
| B7 | Word2World (Nasir, James, Togelius) | 2024 | arXiv | B | 2D precursor of Word2Minecraft |
| B3 | MarioGPT (Sudhakaran et al.) | 2023 | NeurIPS 2023 | B, A | LLM as mutation operator inside novelty search for levels |
| B4 | Level Generation Through LLMs (Todd et al.) | 2023 | FDG 2023 | B | Checks of playability and novelty of LLM levels |
| B5 | Procedural Content Metageneration (Siper, Khalifa, Togelius) | 2026 | IEEE CoG 2026 (accepted) | B, A | LLM mutation/crossover of level generators, not levels |
| B6 | Mortar (Nasir et al.) | 2025 | arXiv | B, A | LLM operators inside a quality-diversity archive for game mechanics |
| B9 | APT (Chen, Gao) | 2024 | arXiv | B | LLM agent builds Minecraft blueprints |
| B8 | MineCEraft (Lee et al.) | 2026 | EMNLP 2026 Findings | B | Benchmark of LLM construction errors in Minecraft |
| C1 | Creative Agents (Cai et al.) | 2025 | UAI 2025, PMLR 286 | C, B | GPT-4V scores Minecraft buildings; checked against 49 people |
| C2 | MLLM-as-a-Judge (Chen et al.) | 2024 | ICML 2024 | C | Pairwise judging agrees with people; 0–10 scoring does not |
| C3 | Large Language Models are not Fair Evaluators (Wang et al.) | 2024 | ACL 2024 | C | Position bias and three calibration methods |
| C4 | Judging LLM-as-a-Judge, MT-Bench (Zheng et al.) | 2023 | NeurIPS 2023 D&B | C | Position, verbosity and self-enhancement bias |
| C5 | VIEScore (Ku et al.) | 2024 | ACL 2024 | C | VLM scores generated images with reasons; Spearman 0.4 against people |
| C6 | Comparing PCG metrics with Human Evaluation in Minecraft Settlement Generation (Hervé, Salge) | 2021 | FDG'21 PCG workshop | C | Which program measures track GDMC human scores |
| C7 | PlayCompass (Zhai et al.) | 2026 | arXiv | C | Fixed anchor rubric plus evolving rubric, judged on game frames |
| D1 | Inverse Design of Urban Procedural Models (Vanegas et al.) | 2012 | ACM TOG 31(6) | D | Search procedural parameters until the output meets target indicators |
| D2 | Interactive Example-Based Urban Layout Synthesis (Aliaga et al.) | 2008 | ACM TOG 27(5) | D | New layouts in the style of an example city |
| D3 | Example-Driven Procedural Urban Roads (Nishida et al.) | 2016 | Computer Graphics Forum 35(6) | D | Road statistics taken from a real city drive street growth |
| D4 | Visual-to-Executable Procedural Reconstruction of Buildings (Zhu et al.) | 2026 | arXiv | D | VLM turns a building photograph into procedural (CGA) parameters |
| D5 | CityCraft (Deng et al.) | 2024 | arXiv | D | LLM plans land use inside a generated city layout |
| D6 | CityDreamer (Xie et al.) | 2024 | CVPR 2024 | D | City generation trained on OpenStreetMap and Google Earth |
| D7 | COHO (He, Aliaga) | 2024 | ECCV 2024 | D | City as one graph of buildings, blocks and communities |

---

## A. LLMs as mutation and crossover operators

### A1. Quality-Diversity through AI Feedback (QDAIF)

- **Authors:** Herbie Bradley, Andrew Dai, Hannah Teufel, Jenny Zhang, Koen Oostermeijer, Marco Bellagente, Jeff Clune, Kenneth Stanley, Grégory Schott, Joel Lehman
- **Year and venue:** 2024, ICLR 2024 (arXiv October 2023)
- **Link:** https://arxiv.org/abs/2310.13032 (full text read at https://arxiv.org/html/2310.13032v4); proceedings: https://proceedings.iclr.cc/paper_files/paper/2024/hash/5b9bef4eae0f574cedbf9f4bf29d8ae7-Abstract-Conference.html (not opened; ICLR 2024 publication confirmed from the OpenReview PDF header in search results)

**Summary.** QDAIF is a MAP-Elites search in which a language model does two jobs. It creates variation with LMX, a few-shot prompt built from parents drawn from the archive (A2). It also scores each candidate: quality from a yes/no question, using the log probability of "yes", and diversity from a question about a named trait such as sentiment or genre. It was tested on short opinion pieces, stories and poems. Six annotators rated five texts from each of 28 runs, two annotators per text (280 annotations). On the diversity label (for example positive, neutral or negative), the AI agreed with a human 73% of the time, 82% when the two people agreed, and 95% when both gave a non-neutral label. On quality, the paper reports that AI and human scores mostly agree, except at the top of the AI's score range (see limitation).

**How to integrate.**
- *Matches the planned pipeline:* LLM variation plus AI-judge fitness, with a periodic human check of the judge. Report a human–judge agreement figure in the same form (percentage agreement on a sample, split by whether the people agree with each other).
- *Would be adapted:* the genome is a JSON object of numeric style settings, not free text, and the judge is a VLM looking at renders, not a text model.
- *Optional, not yet in the design:* QDAIF's diversity axes (sentiment, genre) could become measured city properties, for example mean storey count and street-width variance, kept in a MAP-Elites archive so that the search keeps cities that differ, not only the single best.
- Use QDAIF's own warning (below) to set the human check: sample candidates from the very top of the judge's score range, because that is where the judge was least reliable.

**Limitation for this project.** It was tested only on short English texts judged by a language model, never on images or on numeric parameters. The authors report suspected reward hacking: the correlation between AI and human quality scores "drops when the evaluated quality is in the range 0.995 to 1". A GA that optimises against a VLM judge is likely to reach the same region. The human raters were the authors and colleagues, so the agreement figures may be higher than with outside raters. Diversity axes must be named in advance.

### A2. Language Model Crossover: Variation through Few-Shot Prompting (LMX)

- **Authors:** Elliot Meyerson, Mark J. Nelson, Herbie Bradley, Adam Gaier, Arash Moradi, Amy K. Hoover, Joel Lehman
- **Year and venue:** 2024, ACM Transactions on Evolutionary Learning and Optimization 4(4), Article 27 (arXiv February 2023)
- **Link:** https://arxiv.org/abs/2302.12170 (opened; full text read from the v3 PDF). DOI 10.1145/3694791 (the ACM page refused automated access; venue, volume and article number taken from search results for the NJIT and authors' repository pages, not opened).

**Summary.** LMX puts several parent genomes in a prompt, one per line, and reads the model's continuation as children. The authors show that it produces valid, heritable variation on bit strings, and use it for symbolic regression, sentence style, Stable Diffusion prompts and Python code. The number of valid, new children peaked at about four parents and rose with model size. Ordering the parents in the prompt (for example by fitness) biases the children.

**How to integrate.** Crossover prompt: a one-line header naming the task ("Style settings for a medieval city like Florence:"), then three or four parent genomes as JSON lines sorted from worst to best score, then an open line for the child. Parse each returned line as JSON and reject invalid ones. Temperature plays the role of the mutation rate.

**Limitation for this project.** All experiments used small base models (Pythia, GALACTICA), not instruction-tuned chat models, and fitness was measured by programs (for example CLIP colour scores), not by a VLM judge. The authors state that LMX does not address premature convergence or diversity loss, and that invalid outputs raise cost when the domain is far from the training data, as numeric city settings are.

### A3. Evolution through Large Models (ELM)

- **Authors:** Joel Lehman, Jonathan Gordon, Shawn Jain, Kamal Ndousse, Cathy Yeh, Kenneth O. Stanley
- **Year and venue:** 2022, arXiv preprint (cs.NE)
- **Link:** https://arxiv.org/abs/2206.08896

**Summary.** ELM uses a code model trained on code diffs as the mutation operator in genetic programming. Combined with MAP-Elites, it produced hundreds of thousands of working Python programs for walking robots in the Sodarace simulator, a domain the model had not seen. The generated programs were then used to train a model that outputs a walker suited to a given terrain.

**How to integrate.** Mutation prompt modelled on a diff: show the current genome and ask for a small, named change ("make the streets narrower and the houses taller, as in the photographs"), then apply only the changed keys. Keep a MAP-Elites archive rather than a single population.

**Limitation for this project.** Not peer-reviewed. The genome was code, evaluated by a physics simulation with an exact fitness, so it says nothing about noisy, subjective judges. It relied on a model fine-tuned on diffs, which this project will not have.

### A4. Large Language Models as Optimizers (OPRO)

- **Authors:** Chengrun Yang, Xuezhi Wang, Yifeng Lu, Hanxiao Liu, Quoc V. Le, Denny Zhou, Xinyun Chen
- **Year and venue:** 2024, ICLR 2024 (arXiv September 2023)
- **Link:** https://arxiv.org/abs/2309.03409

**Summary.** OPRO gives the LLM a "meta-prompt" holding a description of the task and earlier solutions with their scores, and asks for a better solution. It was first tested on linear regression and the travelling salesman problem, then used to search for prompts, beating human prompts by up to 8% on GSM8K and up to 50% on Big-Bench Hard.

**How to integrate.** Include the score next to each parent in the mutation prompt, sorted in ascending order, so the model can infer which direction improves fitness. The linear-regression test shows the method can handle numeric parameters, which is close to the style genome.

**Limitation for this project.** OPRO is a single trajectory with no population or crossover, so it tends to converge. The scores were exact (accuracy, tour length); with a noisy VLM score the model may follow noise.

### A5. EvoPrompt

- **Authors:** Qingyan Guo, Rui Wang, Junliang Guo, Bei Li, Kaitao Song, Xu Tan, Guoqing Liu, Jiang Bian, Yujiu Yang
- **Year and venue:** 2024, ICLR 2024 (arXiv September 2023)
- **Link:** https://arxiv.org/abs/2309.08532

**Summary.** EvoPrompt runs a genetic algorithm and differential evolution over prompts, with the LLM doing the crossover and mutation from a written instruction. Selection keeps the prompts that score best on a development set. On 31 datasets it beat human prompts and earlier automatic methods, by up to 25% on Big-Bench Hard.

**How to integrate.** A two-step instruction for chat models: "1. Cross over the following two genomes to make a new one. 2. Mutate the result." Use roulette-wheel selection of parents by fitness, as in the paper's GA.

**Limitation for this project.** Only text prompts with accuracy as fitness were tested; nothing on numeric genomes or visual outcomes.

### A6. Mathematical discoveries from program search with large language models (FunSearch)

- **Authors:** Bernardino Romera-Paredes, Mohammadamin Barekatain, Alexander Novikov, Matej Balog, M. Pawan Kumar, Emilien Dupont, Francisco J. R. Ruiz, Jordan S. Ellenberg, Pengming Wang, Omar Fawzi, Pushmeet Kohli, Alhussein Fawzi
- **Year and venue:** 2024, Nature 625, 468–475 (online December 2023)
- **Link:** DOI https://doi.org/10.1038/s41586-023-06924-6 (Nature redirected to a login page; record opened through a PubMed search, PMID 38096900)

**Summary.** FunSearch pairs an LLM that writes programs with an automatic evaluator, inside an evolutionary loop. It found new results on the cap set problem and better heuristics for bin packing. Its successor, AlphaEvolve (Novikov et al., 2025, https://arxiv.org/abs/2506.13131, white paper), extends the idea to whole code files.

**How to integrate.** Split the population into islands, for example one per development city, and reset the weakest islands from the best of the others now and then. This keeps diversity without hand-built niches.

**Limitation for this project.** It depends on a fast, exact evaluator and on very large numbers of samples. A VLM judge on Minecraft renders is slow and noisy, so the sample budget here is orders of magnitude smaller.

### A7. Evolving Interpretable Visual Classifiers with Large Language Models

- **Authors:** Mia Chiquier, Utkarsh Mall, Carl Vondrick
- **Year and venue:** 2024, ECCV 2024 (arXiv April 2024)
- **Link:** https://arxiv.org/abs/2404.09941 (ECVA PDF also opened)

**Summary.** The method evolves sets of text attributes for image classification. The LLM replaces the mutation and crossover steps: for each class it receives earlier attribute sets in increasing order of performance and proposes new ones. Fitness comes from a vision-language model (CLIP-style similarity between images and attributes). It improved on baselines by 18.4% on five iNaturalist sets.

**How to integrate.** It is the nearest published case of "LLM proposes, vision model scores". Its prompt (parents in increasing order of score) matches OPRO and LMX.

**Limitation for this project.** The vision model gives a fixed similarity, not a judgement of quality against criteria; the genome is a list of words. It does not show that a VLM can rank generated scenes.

---

## B. LLMs and VLMs generating game content, including Minecraft

### B1. 3D Building Generation in Minecraft via Large Language Models (T2BM)

- **Authors:** Shiying Hu, Zengrong Huang, Chengpeng Hu, Jialin Liu
- **Year and venue:** 2024, IEEE Conference on Games (CoG 2024)
- **Link:** https://arxiv.org/abs/2406.08751 (full text read at https://arxiv.org/html/2406.08751v1)

**Summary.** T2BM turns a short text request into one Minecraft building in three stages: prompt refinement, an LLM writes a JSON "interlayer" (walls as start and end coordinates, doors and beds as single blocks), and a repairer fixes invalid block names before placing blocks with GDPC, the GDMC Python client. It used GPT-3.5 and GPT-4. Evaluation was automatic, over 50 runs per setting: GPT-4 with refined prompts gave a connected structure in 82% of runs, used all requested materials in 48%, and did both in 38%.

**How to integrate.** It is the only paper found that puts LLM output into Minecraft through the GDMC tool chain. Its repair step (unknown block names replaced by a default, illegal properties dropped) is a model for validating LLM-proposed genomes: clamp every setting to its allowed range before building.

**Limitation for this project.** One building per prompt, no terrain, no settlement and no style target. Even with GPT-4 only 38% of buildings were both complete and correct, which supports keeping the LLM out of block placement and limiting it to style settings.

### B2. Word2Minecraft: Generating 3D Game Levels through Large Language Models

- **Authors:** Shuo Huang, Muhammad Umair Nasir, Steven James, Julian Togelius
- **Year and venue:** 2025, arXiv preprint
- **Link:** https://arxiv.org/abs/2503.16536

**Summary.** An LLM turns a structured story into a playable Minecraft level, with a scaling algorithm to keep the layout consistent. Levels were rated by metrics and by people; GPT-4-Turbo did better on story coherence and GPT-4o-Mini on aesthetic appeal.

**How to integrate.** Its use of human ratings of aesthetic appeal alongside metrics is a model for the human check in this project.

**Limitation for this project.** Levels are small game maps, not settlements; no evolution and no VLM judge. The finding that the smaller model scored higher on aesthetics warns that a single judge model's taste is not a stable target.

### B3. MarioGPT: Open-Ended Text2Level Generation through Large Language Models

- **Authors:** Shyam Sudhakaran, Miguel González-Duque, Claire Glanois, Matthias Freiberger, Elias Najarro, Sebastian Risi
- **Year and venue:** 2023, NeurIPS 2023
- **Link:** https://arxiv.org/abs/2302.05981; https://neurips.cc/virtual/2023/poster/71191

**Summary.** A GPT-2 model fine-tuned on Super Mario Bros levels generates tile levels from text prompts. Inside novelty search, the model mutates a section of a selected level, which gave a varied archive of levels from a small starting set.

**How to integrate.** Novelty search, with a behaviour descriptor taken from the built city (for example street density and mean plot size), is an alternative to pure fitness that keeps the population from collapsing onto one judge-pleasing city.

**Limitation for this project.** The model was fine-tuned on existing levels in a 2D tile format; no such corpus exists for medieval Minecraft cities, and the project uses a general model without fine-tuning.

### B4. Level Generation Through Large Language Models

- **Authors:** Graham Todd, Sam Earle, Muhammad Umair Nasir, Michael Cerny Green, Julian Togelius
- **Year and venue:** 2023, FDG 2023 (DOI 10.1145/3582437.3587211)
- **Link:** https://arxiv.org/abs/2302.05817

**Summary.** Fine-tuned LLMs generate Sokoban levels; the share of playable, new levels rises with dataset size. Early tests of control by prompt are reported.

**How to integrate.** Its playability and novelty checks map to the program measures (walkability, terrain change) that sit beside the VLM judges.

**Limitation for this project.** Small 2D puzzles where playability is exact; nothing on aesthetics or 3D.

### B5. Procedural Content Metageneration via Program Search and Continual Abstraction Discovery

- **Authors:** Matthew Siper, Ahmed Khalifa, Julian Togelius
- **Year and venue:** 2026, accepted at IEEE CoG 2026
- **Link:** https://arxiv.org/abs/2608.17947

**Summary.** LLM mutation and crossover evolve whole Python level generators for Sokoban, Zelda, Dangerous Dave and Lode Runner. Helper functions that recur in good programs are moved into a shared library, which raised final fitness in all eight comparisons over 160 runs.

**How to integrate.** A later step for the project: evolve parts of the generator code (for example the plot-splitting rule), not only the numeric settings.

**Limitation for this project.** 2D tile games with automatic fitness; very recent and not yet in published proceedings.

### B6. Mortar: Evolving Mechanics for Automatic Game Design

- **Authors:** Muhammad U. Nasir, Yuchen Li, Steven James, Julian Togelius
- **Year and venue:** 2025, arXiv preprint
- **Link:** https://arxiv.org/abs/2601.00105

**Summary.** A quality-diversity algorithm with LLM operators evolves game mechanics; each mechanic is scored by whether stronger players beat weaker ones in games built from it. Includes ablations and a user study.

**How to integrate.** Shows LLM mutation, "diversity mutation" and crossover inside a QD archive in a games setting.

**Limitation for this project.** Fitness is an automatic skill-ordering measure, not a visual judgement.

### B7–B9. Minecraft construction by LLM agents, and Word2World (brief)

- **APT** (Jun Yu Chen, Tao Gao; 2024, arXiv; https://arxiv.org/abs/2411.17255): an LLM agent with memory and reflection plans blueprints and builds structures, including Redstone, in Minecraft. Limitation: single structures from instructions; no settlement or terrain adaptation.
- **MineCEraft** (Sewoong Lee, Risham Sidhu, Julia Hockenmaier, Yoonhwa Jung; 2026, EMNLP 2026 Findings; https://arxiv.org/abs/2608.28884): 723 expert-written, checkable construction tasks in 17 categories, with an error analysis of current LLMs. Useful as evidence that LLMs still make spatial errors, which supports giving the LLM only the style settings.
- **Word2World** (B7 in the table; Muhammad U. Nasir, Steven James, Julian Togelius; 2024, arXiv; https://arxiv.org/abs/2405.06686): LLMs write a story and place tiles to make 2D game worlds; the 2D precursor of B2.

### GDMC-specific LLM work

**No peer-reviewed paper was found that uses an LLM or VLM in a GDMC settlement generator, or to judge GDMC settlements.** What exists:

- **T2BM (B1)** cites GDMC and uses GDPC, but builds single buildings, not settlements, and was not a competition entry.
- **GDMC 2023 entry "Collapsing Water Waves" (MGAIA, Leiden University):** the competition page says it "uses a large language model (LLM) to add a story to the settlement". https://gendesignmc.wikidot.com/wiki:2023-settlement-generation-competition
- **GDMC 2026 winner, Team Merge Conflict (Leiden):** the repository README says an optional OpenAI key is used only by the chronicle generator to write the settlement's book (https://github.com/Merge-Conflict-Leiden/GDMC-2026). The university news article reports that the team tried LLMs for building and found that "the models really seemed to struggle with reasoning about three-dimensional space", so they used hand-made templates instead (https://www.student.universiteitleiden.nl/en/news/2026/09/can-ai-build-a-beautiful-city-in-minecraft-these-leiden-students-did-it-better). These are a README and a news article, not papers.
- The 2024 and 2025 competition pages mention no LLM entries; the 2025 rules allow "external AI calls". Judging is by people on the four criteria.

So using LLMs to *evolve style settings* and VLMs to *judge* settlements appears to be new within GDMC, which the report can state as part of its originality, with the 2026 winner's remark as evidence for why the LLM is kept away from block placement.

---

## C. LLMs and VLMs as judges

### C1. Creative Agents: Empowering Agents with Imagination for Creative Tasks

- **Authors:** Penglin Cai, Chi Zhang, Yuhui Fu, Haoqi Yuan, Zongqing Lu
- **Year and venue:** 2025, Proceedings of the 41st Conference on Uncertainty in Artificial Intelligence (UAI 2025), PMLR 286:471–496 (arXiv December 2023)
- **Link:** https://arxiv.org/abs/2312.02519 (full text read at https://arxiv.org/html/2312.02519v2); https://proceedings.mlr.press/v286/cai25a.html

**Summary.** Agents build Minecraft buildings from text instructions. GPT-4V acts as the judge in two modes: pairwise (instruction plus two images, which is better, turned into Elo ratings) and scoring (instruction plus one image, 0–10 on correctness, complexity, quality and functionality, summed to 40). Against 49 human raters, regression of GPT-4V scores on human scores gave significant positive coefficients for every criterion (p ≤ 0.009), and both rankings agreed on the top two agents.

**How to integrate.** The closest published template for the project's VLM judges: Minecraft renders, four criteria scored 0–10, and a check against people. Reuse its two modes, and its method of standardising each rater's scores before comparing with the judge.

**Limitation for this project.** Single buildings on flat ground, not settlements on terrain; no reference photographs, so "likeness to a real city" was never tested. The part of the paper read reports regression coefficients rather than a correlation or agreement rate, which says little about how often GPT-4V and people would rank two cities the same way.

### C2. MLLM-as-a-Judge: Assessing Multimodal LLM-as-a-Judge with Vision-Language Benchmark

- **Authors:** Dongping Chen, Ruoxi Chen, Shilin Zhang, Yinuo Liu, Yaochen Wang, Huichi Zhou, Qihui Zhang, Yao Wan, Pan Zhou, Lichao Sun
- **Year and venue:** 2024, ICML 2024 (oral)
- **Link:** https://arxiv.org/abs/2402.04788

**Summary.** A benchmark for multimodal models as judges in three formats: scoring, pair comparison and batch ranking. Models came close to people in pair comparison but differed markedly in scoring and ranking, and showed biases, hallucinations and inconsistent judgements, including GPT-4V.

**How to integrate.** This bears directly on a design choice. The project plans absolute 0–10 scores per criterion, the format this paper found least reliable. Use pairwise comparison for selection (tournament selection: "which of these two cities is more like the photographs of Florence?") and keep 0–10 scores only for logging.

**Limitation for this project.** The images are general vision-language tasks, not renders of generated content; results for Minecraft scenes may differ.

### C3. Large Language Models are not Fair Evaluators

- **Authors:** Peiyi Wang, Lei Li, Liang Chen, Zefan Cai, Dawei Zhu, Binghuai Lin, Yunbo Cao, Qi Liu, Tianyu Liu, Zhifang Sui
- **Year and venue:** 2024, ACL 2024 (Long Papers), pp. 9440–9450, DOI 10.18653/v1/2024.acl-long.511
- **Link:** https://arxiv.org/abs/2305.17926; https://aclanthology.org/2024.acl-long.511 (not opened; ACL details from search results)

**Summary.** Swapping the order of two answers changed the LLM judge's verdict; with ChatGPT as judge, Vicuna-13B beat ChatGPT on 66 of 80 questions in one order. Three fixes are proposed: ask for evidence before the score, average over both orders, and send uncertain cases to a person.

**How to integrate.** For every pairwise judgement, ask twice with the two renders swapped and count a win only when both orders agree; ask the VLM to describe evidence (street widths, roof colours, materials) before scoring; send pairs where the two orders disagree to the human check.

**Limitation for this project.** Text answers only; the size of position bias for image pairs is not measured.

### C4. Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena

- **Authors:** Lianmin Zheng, Wei-Lin Chiang, Ying Sheng, Siyuan Zhuang, Zhanghao Wu, Yonghao Zhuang, Zi Lin, Zhuohan Li, Dacheng Li, Eric P. Xing, Hao Zhang, Joseph E. Gonzalez, Ion Stoica
- **Year and venue:** 2023, NeurIPS 2023 Datasets and Benchmarks Track
- **Link:** https://arxiv.org/abs/2306.05685

**Summary.** GPT-4 as a judge agreed with people over 80% of the time, about the same as people agree with each other. The paper names position, verbosity and self-enhancement bias.

**How to integrate.** Self-enhancement bias suggests using a different model family for the judges from the one proposing mutations, so the judge does not favour its own proposals.

**Limitation for this project.** Chat answers, not images; the agreement figure should not be assumed for renders.

### C5. VIEScore: Towards Explainable Metrics for Conditional Image Synthesis Evaluation

- **Authors:** Max Ku, Dongfu Jiang, Cong Wei, Xiang Yue, Wenhu Chen
- **Year and venue:** 2024, ACL 2024 (main)
- **Link:** https://arxiv.org/abs/2312.14867

**Summary.** A multimodal model scores generated images with a written reason, without training. With GPT-4o it reached Spearman 0.4 with people, against 0.45 between people; open models did much worse.

**How to integrate.** A realistic ceiling for the VLM judges: expect correlation with the human check of about 0.4, and report it. Keep the judge's written reason in the log as evidence for the narrative and aesthetics scores.

**Limitation for this project.** Natural and edited images, not game renders; the weak results for open models matter if cost forces a smaller judge.

### C6. Comparing PCG metrics with Human Evaluation in Minecraft Settlement Generation

- **Authors:** Jean-Baptiste Hervé, Christoph Salge
- **Year and venue:** 2021, FDG'21 workshop on procedural content generation
- **Link:** https://arxiv.org/abs/2107.02457

**Summary.** Existing PCG metrics, and some new ones, were computed on GDMC settlements and compared with the competition's human scores using information gain and correlation. Counts of specific elements, block diversity and the presence of crafting materials showed some relation to human scores.

**How to integrate.** Supports the program measures in the judging panel and suggests adding block diversity. It is from the University of Hertfordshire and uses GDMC data, so it ties the project to its own competition.

**Limitation for this project.** Exploratory, on a small set of entries; the relations found were weak and no learned or VLM judge was tested.

### C7. PlayCompass: Recursive Self-Improvement for Game Generation with Visually Grounded Evolving Rubrics

- **Authors:** Fuxiang Zhai, Sixiang Chen, Tengjun Huang, Lei Zhu
- **Year and venue:** 2026, arXiv preprint
- **Link:** https://arxiv.org/abs/2611.36378

**Summary.** Games written by coding agents are improved in rounds using a fixed "anchor" rubric plus an evolving rubric checked against gameplay frames. On 55 tasks it improved every task and people preferred its games on 25 of 30.

**How to integrate.** Keep the four GDMC criteria as a fixed anchor rubric and let the judge add city-specific checks from the photographs (for example "terracotta roofs" for Florence).

**Limitation for this project.** Very recent, not peer-reviewed; small browser games, not 3D settlements.

---

## D. Generating cities in the style of real places

### D1. Inverse Design of Urban Procedural Models

- **Authors:** Carlos A. Vanegas, Ignacio Garcia-Dorado, Daniel G. Aliaga, Bedrich Benes, Paul Waddell
- **Year and venue:** 2012, ACM Transactions on Graphics 31(6), Article 168 (SIGGRAPH Asia 2012)
- **Link:** DOI https://doi.org/10.1145/2366145.2366187 (record opened via Crossref; ACM page refused automated access); PDF https://www.cs.purdue.edu/homes/bbenes/papers/Vanegas12ToG.pdf (not opened; summary from search results)

**Summary.** Instead of setting a procedural city model's parameters by hand, the user states target indicators, and a search over the parameters finds a city that meets them.

**How to integrate.** The same framing as this project: style settings are the procedural parameters and the judging panel supplies the indicators. It is the classical, non-LLM baseline for the GA.

**Limitation for this project.** Indicators are numeric and computed by program; there is no judgement of appearance or likeness to photographs.

### D2. Interactive Example-Based Urban Layout Synthesis

- **Authors:** Daniel G. Aliaga, Carlos A. Vanegas, Bedřich Beneš
- **Year and venue:** 2008, ACM Transactions on Graphics 27(5), Article 160 (SIGGRAPH Asia 2008)
- **Link:** DOI https://doi.org/10.1145/1409060.1409113 (record opened via Crossref); https://cs.purdue.edu/cgvlab/www/publications/Aliaga08ToG (not opened; summary from search results)

**Summary.** New urban layouts are synthesised from an example city, combining structure-based synthesis of streets and parcels with image-based synthesis of aerial imagery.

**How to integrate.** Supports taking street and parcel statistics from OpenStreetMap for Barcelona and Florence as targets for the program measures of likeness.

**Limitation for this project.** Needs a map of the example city as input; the project's input is photographs, from which street structure is hard to recover.

### D3. Example-Driven Procedural Urban Roads

- **Authors:** Gen Nishida, Ignacio Garcia-Dorado, Daniel G. Aliaga
- **Year and venue:** 2016, Computer Graphics Forum 35(6), 5–17
- **Link:** DOI 10.1111/cgf.12728; record opened at https://www.cs.purdue.edu/cgvlab/www/publications/nishida2016example (summary from search results for the Eurographics library record, https://diglib.eg.org/handle/10.1111/cgf12728, not opened)

**Summary.** Road networks grow from a real example, by copying patches of the example or by following statistics drawn from it, up to 200 km² and 3,500 km of road.

**How to integrate.** A way to make street style a genome setting: street-segment length and junction-angle distributions taken from the example city, used as costs in the least-cost street search.

**Limitation for this project.** Roads only, on flat terrain; Minecraft maps are hilly and small.

### D4. Visual-to-Executable Procedural Reconstruction of Buildings

- **Authors:** Zichong Zhu, Zhihao Liu, Andrei Sharf, Zhanglin Cheng
- **Year and venue:** 2026, arXiv preprint
- **Link:** https://arxiv.org/abs/2611.03143

**Summary.** From one photograph of a building, the method predicts a facade layout tree and procedural attributes, compiled into CGA programs; the search results describe a tuned Qwen-VL model for the first stage.

**How to integrate.** The closest work to "photograph in, style settings out": a VLM could read facade rhythm, storey count and window spacing from the city photographs to set the initial genome, before the GA refines it.

**Limitation for this project.** Single facades, not city form; a recent preprint.

### D5–D7. Learned city generators (brief)

- **CityCraft** (Jie Deng, Wenhao Chai and others; 2024, arXiv; https://arxiv.org/abs/2406.04983): a diffusion model creates a 2D city layout, an LLM plans land use from a user prompt, and assets are placed in Blender. The LLM-for-land-use step is a model for assigning plot uses. Limitation: modern cities and a trained layout model.
- **CityDreamer** (Haozhe Xie, Zhaoxi Chen, Fangzhou Hong, Ziwei Liu; 2024, CVPR 2024; https://arxiv.org/abs/2309.00610): generative model of unbounded 3D cities trained on OpenStreetMap and Google Earth. Limitation: neural rendering, not editable blocks; trained on modern cities.
- **COHO** (Liu He, Daniel Aliaga; 2024, ECCV 2024; https://arxiv.org/abs/2407.11294): a graph masked autoencoder generates city layouts from a graph of buildings, blocks and communities, trained on 330 US cities. Limitation: US grid cities, far from medieval street patterns.

---

## Recommendation for the Related Work page

**Recommended source: Bradley et al. (2024), *Quality-Diversity through AI Feedback*, ICLR 2024 (A1).**

Reasons, against the rubric:

1. **It is the closest match to the whole technique.** It is the only peer-reviewed paper found that uses a language model for *both* variation and fitness and then measures how well the AI judge agrees with people. That is the project's GA plus judging panel plus human check.
2. **"Taken directly" and "adapted" can be separated, once the code exists.** No GA or LLM code is in the repository yet (17 December 2026), so the rubric's "used and adapted" requirement is met only if the GA is built as below.
   - *Matches the planned pipeline (would be taken directly):* LLM-generated variation of parents drawn from the population; an AI judge as the fitness function; a human sample to measure judge agreement, reported as a percentage.
   - *Would be adapted:* text genome becomes a JSON genome of numeric style settings; a text judge becomes VLM judges on renders and photographs.
   - *Would have to be adopted to claim more (not yet in the design):* the LMX few-shot prompt format; QDAIF's diversity archive, with measured city properties as axes; pairwise judging in place of 0–10 scores (following C2 and C3). The brief currently has the judges *scoring* renders, so the choice between absolute scores and pairwise comparison is still open.
3. **It has a specific, accurate limitation that the project can test.** QDAIF was only tested on short texts with a text judge. Its headline agreement figures (73–95%) are for diversity labels, not quality, and the authors report suspected reward hacking where the judge's quality scores were highest (correlation with people dropped for scores of 0.995–1). The human raters were the authors and colleagues. The project's human check every few generations is a direct test of whether the same happens with a VLM judge on Minecraft renders, and the held-out city (Split) tests whether the evolved style generalises.

**Runners-up**

1. **Meyerson et al. (2024), *Language Model Crossover*, ACM TELO (A2).** Choose this if the report focuses only on the crossover operator. It gives the exact prompt format, and its limitations (small base models only; it does not address diversity loss) are specific. It does not cover the judge.
2. **Cai et al. (2025), *Creative Agents*, UAI 2025 (C1).** Choose this if the report focuses on the VLM judges. It is in Minecraft and uses four criteria scored 0–10 by GPT-4V, checked against 49 people; it has no evolution and no reference photographs.
3. **Hu et al. (2024), *3D Building Generation in Minecraft via LLMs*, IEEE CoG 2024 (B1).** It is the only GDMC-adjacent LLM paper. It is weaker as a source the project *used*, since the project does not ask the LLM to place blocks, but its 38% complete-and-correct rate is a good reason for not doing so.

Pair whichever source is chosen with C2 (MLLM-as-a-Judge) in the Approach or Critique: it found that absolute scores from multimodal judges agree poorly with people while pairwise comparison agrees well, which argues for pairwise selection in the GA.

---

## References

1. Bradley, H., Dai, A., Teufel, H., Zhang, J., Oostermeijer, K., Bellagente, M., Clune, J., Stanley, K., Schott, G. and Lehman, J. (2024) 'Quality-Diversity through AI Feedback', *ICLR 2024*. https://arxiv.org/abs/2310.13032
2. Meyerson, E., Nelson, M. J., Bradley, H., Gaier, A., Moradi, A., Hoover, A. K. and Lehman, J. (2024) 'Language Model Crossover: Variation through Few-Shot Prompting', *ACM Transactions on Evolutionary Learning and Optimization*, 4(4), Article 27. https://doi.org/10.1145/3694791 ; https://arxiv.org/abs/2302.12170
3. Lehman, J., Gordon, J., Jain, S., Ndousse, K., Yeh, C. and Stanley, K. O. (2022) 'Evolution through Large Models', arXiv:2206.08896. https://arxiv.org/abs/2206.08896
4. Yang, C., Wang, X., Lu, Y., Liu, H., Le, Q. V., Zhou, D. and Chen, X. (2024) 'Large Language Models as Optimizers', *ICLR 2024*. https://arxiv.org/abs/2309.03409
5. Guo, Q., Wang, R., Guo, J., Li, B., Song, K., Tan, X., Liu, G., Bian, J. and Yang, Y. (2024) 'EvoPrompt: Connecting LLMs with Evolutionary Algorithms Yields Powerful Prompt Optimizers', *ICLR 2024*. https://arxiv.org/abs/2309.08532
6. Romera-Paredes, B. et al. (2024) 'Mathematical discoveries from program search with large language models', *Nature*, 625, 468–475. https://doi.org/10.1038/s41586-023-06924-6
7. Novikov, A. et al. (2025) 'AlphaEvolve: A coding agent for scientific and algorithmic discovery', arXiv:2506.13131. https://arxiv.org/abs/2506.13131
8. Chiquier, M., Mall, U. and Vondrick, C. (2024) 'Evolving Interpretable Visual Classifiers with Large Language Models', *ECCV 2024*. https://arxiv.org/abs/2404.09941
9. Hu, S., Huang, Z., Hu, C. and Liu, J. (2024) '3D Building Generation in Minecraft via Large Language Models', *IEEE Conference on Games 2024*. https://arxiv.org/abs/2406.08751
10. Huang, S., Nasir, M. U., James, S. and Togelius, J. (2025) 'Word2Minecraft: Generating 3D Game Levels through Large Language Models', arXiv:2503.16536. https://arxiv.org/abs/2503.16536
11. Sudhakaran, S., González-Duque, M., Glanois, C., Freiberger, M., Najarro, E. and Risi, S. (2023) 'MarioGPT: Open-Ended Text2Level Generation through Large Language Models', *NeurIPS 2023*. https://arxiv.org/abs/2302.05981
12. Todd, G., Earle, S., Nasir, M. U., Green, M. C. and Togelius, J. (2023) 'Level Generation Through Large Language Models', *FDG 2023*. https://doi.org/10.1145/3582437.3587211 ; https://arxiv.org/abs/2302.05817
13. Siper, M., Khalifa, A. and Togelius, J. (2026) 'Procedural Content Metageneration via Program Search and Continual Abstraction Discovery', accepted at *IEEE CoG 2026*. https://arxiv.org/abs/2608.17947
14. Nasir, M. U., Li, Y., James, S. and Togelius, J. (2025) 'Mortar: Evolving Mechanics for Automatic Game Design', arXiv:2601.00105. https://arxiv.org/abs/2601.00105
15. Nasir, M. U., James, S. and Togelius, J. (2024) 'Word2World: Generating Stories and Worlds through Large Language Models', arXiv:2405.06686. https://arxiv.org/abs/2405.06686
16. Chen, J. Y. and Gao, T. (2024) 'APT: Architectural Planning and Text-to-Blueprint Construction Using Large Language Models for Open-World Agents', arXiv:2411.17255. https://arxiv.org/abs/2411.17255
17. Lee, S., Sidhu, R., Hockenmaier, J. and Jung, Y. (2026) 'MineCEraft: Evaluating Language Models as Construction Engineers in the World of Minecraft', *Findings of EMNLP 2026*. https://arxiv.org/abs/2608.28884
18. Cai, P., Zhang, C., Fu, Y., Yuan, H. and Lu, Z. (2025) 'Creative Agents: Empowering Agents with Imagination for Creative Tasks', *Proceedings of UAI 2025*, PMLR 286, 471–496. https://proceedings.mlr.press/v286/cai25a.html ; https://arxiv.org/abs/2312.02519
19. Chen, D. et al. (2024) 'MLLM-as-a-Judge: Assessing Multimodal LLM-as-a-Judge with Vision-Language Benchmark', *ICML 2024*. https://arxiv.org/abs/2402.04788
20. Wang, P. et al. (2024) 'Large Language Models are not Fair Evaluators', *Proceedings of ACL 2024 (Long Papers)*, 9440–9450. https://aclanthology.org/2024.acl-long.511
21. Zheng, L. et al. (2023) 'Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena', *NeurIPS 2023 Datasets and Benchmarks Track*. https://arxiv.org/abs/2306.05685
22. Ku, M., Jiang, D., Wei, C., Yue, X. and Chen, W. (2024) 'VIEScore: Towards Explainable Metrics for Conditional Image Synthesis Evaluation', *ACL 2024*. https://arxiv.org/abs/2312.14867
23. Hervé, J.-B. and Salge, C. (2021) 'Comparing PCG metrics with Human Evaluation in Minecraft Settlement Generation', *FDG'21 PCG workshop*. https://arxiv.org/abs/2107.02457
24. Zhai, F., Chen, S., Huang, T. and Zhu, L. (2026) 'PlayCompass: Recursive Self-Improvement for Game Generation with Visually Grounded Evolving Rubrics', arXiv:2611.36378. https://arxiv.org/abs/2611.36378
25. Vanegas, C. A., Garcia-Dorado, I., Aliaga, D. G., Benes, B. and Waddell, P. (2012) 'Inverse design of urban procedural models', *ACM Transactions on Graphics*, 31(6), Article 168. https://doi.org/10.1145/2366145.2366187
26. Aliaga, D. G., Vanegas, C. A. and Beneš, B. (2008) 'Interactive example-based urban layout synthesis', *ACM Transactions on Graphics*, 27(5), Article 160. https://doi.org/10.1145/1409060.1409113
27. Nishida, G., Garcia-Dorado, I. and Aliaga, D. G. (2016) 'Example-Driven Procedural Urban Roads', *Computer Graphics Forum*, 35(6), 5–17. https://doi.org/10.1111/cgf.12728
28. Zhu, Z., Liu, Z., Sharf, A. and Cheng, Z. (2026) 'Visual-to-Executable Procedural Reconstruction of Buildings', arXiv:2611.03143. https://arxiv.org/abs/2611.03143
29. Deng, J., Chai, W. et al. (2024) 'CityCraft: A Real Crafter for 3D City Generation', arXiv:2406.04983. https://arxiv.org/abs/2406.04983
30. Xie, H., Chen, Z., Hong, F. and Liu, Z. (2024) 'CityDreamer: Compositional Generative Model of Unbounded 3D Cities', *CVPR 2024*. https://arxiv.org/abs/2309.00610
31. He, L. and Aliaga, D. (2024) 'COHO: Context-Sensitive City-Scale Hierarchical Urban Layout Generation', *ECCV 2024*. https://arxiv.org/abs/2407.11294
32. Generative Design in Minecraft (2023, 2024, 2025) settlement generation competition pages. https://gendesignmc.wikidot.com/wiki:2023-settlement-generation-competition ; https://gendesignmc.wikidot.com/wiki:2024-settlement-generation-competition ; https://gendesignmc.wikidot.com/wiki:2025-settlement-generation-competition
33. Team Merge Conflict (2026) GDMC-2026 entry, README. https://github.com/Merge-Conflict-Leiden/GDMC-2026 ; Leiden University news (September 2026). https://www.student.universiteitleiden.nl/en/news/2026/09/can-ai-build-a-beautiful-city-in-minecraft-these-leiden-students-did-it-better
