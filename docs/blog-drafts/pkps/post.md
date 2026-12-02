---
layout: post
title: "A few cached answers can stand in for a benchmark run"
date: 2026-12-01
published: true
category: Research
# image: /assets/img/blogs/<banner>.webp   (banner not made yet)
authors:
  - name: "Hayden Helm"
  - name: "Avijit Ghosh"
  - name: "Ben Johnson"
  - name: "Carey Priebe"
tags:
  - "Benchmarks"
  - "AI Evaluation"
  - "Every Eval Ever"
description: "PKPS predicts a model's benchmark score from how it answers a few questions, even when models answered different questions, and our Hugging Face Space now applies it to the whole Every Eval Ever store every week."
---

<div class="pkps-post tex2jax_ignore mathjax_ignore" markdown="1">

<style>
.pkps-post {
  --s1: #257de0; --s2: #f47230; --s3: #00b894; --s4: #f2a600; --s5: #ee7fac;
  --w1: #84b9f3; --w2: #338ced; --w3: #1757ac;
  font-family: 'Inter', sans-serif;
  font-size: 16px;
  line-height: 1.66;
  color: var(--fg);
}
[data-theme="dark"] .pkps-post {
  --s1: #338ced; --s2: #e76624; --s3: #00a888; --s4: #d28e05; --s5: #e24d8b;
  --w1: #1757ac; --w2: #338ced; --w3: #9dc8f7;
}
.pkps-post * { box-sizing: border-box; }
.pkps-post p { margin: 0 auto 20px; max-width: 760px; }
.pkps-post a { color: inherit; text-decoration-thickness: .055em; text-underline-offset: .17em; text-decoration-color: color-mix(in srgb, var(--accent) 55%, transparent); }
.pkps-post a:hover { color: var(--accent); text-decoration-color: currentColor; }
.pkps-post strong { font-weight: 700; color: var(--fg); }
.pkps-post code { font-family: 'IBM Plex Mono', monospace; font-size: .86em; background: var(--bg-surface); padding: 1px 5px; border-radius: 3px; }
.pkps-post h2 { max-width: 760px; margin: 72px auto 20px; padding-top: 24px; padding-bottom: 0; border-top: 1px solid var(--border-strong); border-bottom: 0; font-family: 'Inter', sans-serif; font-size: clamp(24px, 3.6vw, 35px); line-height: 1.14; font-weight: 650; letter-spacing: -0.03em; }
.pkps-post h3 { max-width: 760px; margin: 34px auto 8px; font-family: 'Inter', sans-serif; font-size: 18px; line-height: 1.3; font-weight: 650; letter-spacing: -0.01em; }
.pkps-post .bluf { max-width: 760px; margin: 8px auto 36px; padding: 22px 26px 24px; background: var(--bg-subtle); border: 1px solid var(--border); border-left: 3px solid var(--accent); border-radius: 4px; font-size: 16.5px; line-height: 1.62; }
.pkps-post .bluf strong { display: block; margin-bottom: 8px; color: var(--accent); font-family: 'IBM Plex Mono', monospace; font-size: 12px; font-weight: 600; letter-spacing: .12em; text-transform: uppercase; }
.pkps-post .callout { max-width: 760px; margin: 30px auto; padding: 18px 0 18px 20px; border-left: 3px solid var(--accent); font-size: 16.5px; line-height: 1.6; }
.pkps-post .callout strong { color: var(--accent); }
.pkps-post .evidence-needed { background: color-mix(in srgb, #f2a600 22%, transparent); padding: 0 4px; border-radius: 3px; font-family: 'IBM Plex Mono', monospace; font-size: .85em; }
.pkps-post .figure { max-width: 760px; width: 100%; margin: 46px auto; padding: 0; border-top: 1px solid var(--border-strong); border-bottom: 1px solid var(--border); background: transparent; }
.pkps-post .chart-title { margin: 16px 0 2px; font-size: 14px; font-weight: 650; line-height: 1.35; color: var(--fg); }
.pkps-post .chart-subtitle { margin: 0 0 14px; color: var(--fg-muted); font-size: 12px; line-height: 1.45; }
.pkps-post .chart-legend { display: flex; flex-wrap: wrap; gap: 8px 18px; margin: 0 0 12px; color: var(--fg-muted); font-size: 11.5px; line-height: 1.35; }
.pkps-post .legend-item { display: inline-flex; align-items: center; gap: 6px; }
.pkps-post .legend-line { width: 18px; height: 2px; background: var(--series); position: relative; display: inline-block; }
.pkps-post .legend-line::after { content: ""; position: absolute; left: 5px; top: -3px; width: 8px; height: 8px; border-radius: 50%; background: var(--series); }
.pkps-post .legend-swatch-sq { width: 12px; height: 12px; border-radius: 2px; display: inline-block; }
.pkps-post .line-chart { position: relative; }
.pkps-post .line-chart svg, .pkps-post .schematic svg { display: block; width: 100%; height: auto; font-family: 'Inter', sans-serif; }
.pkps-post .grid-line { stroke: var(--border); stroke-width: 1; }
.pkps-post .axis-line, .pkps-post .tick-mark { stroke: var(--border-strong); stroke-width: 1; }
.pkps-post .tick { fill: var(--fg-muted); font-size: 11px; font-variant-numeric: tabular-nums; }
.pkps-post .axis-title { fill: var(--fg-muted); font-size: 11.5px; }
.pkps-post .crosshair { stroke: var(--fg-subtle); stroke-width: 1; transition: opacity 120ms ease; }
.pkps-post .series-line { fill: none; stroke: var(--series); stroke-width: 2; stroke-linejoin: round; stroke-linecap: round; }
.pkps-post .series-dot { fill: var(--series); stroke: var(--bg); stroke-width: 2; }
.pkps-post .direct-label { fill: var(--fg); font-size: 11.5px; font-weight: 600; }
.pkps-post .hover-col { fill: transparent; cursor: crosshair; outline: none; }
.pkps-post .hover-col:focus-visible { stroke: var(--accent); stroke-width: 1; }
.pkps-post .chart-tooltip { position: absolute; top: 8px; min-width: 230px; padding: 8px 10px; background: var(--bg); border: 1px solid var(--border-strong); border-radius: 4px; box-shadow: var(--shadow-card); font-size: 12px; line-height: 1.45; pointer-events: none; z-index: 2; }
.pkps-post .tt-head { font-weight: 650; margin-bottom: 4px; }
.pkps-post .tt-row { display: grid; grid-template-columns: 14px 1fr auto; gap: 6px; align-items: center; }
.pkps-post .tt-key { width: 10px; height: 10px; border-radius: 50%; background: var(--series); }
.pkps-post .tt-val { font-family: 'IBM Plex Mono', monospace; font-variant-numeric: tabular-nums; color: var(--fg-muted); }
.pkps-post .table-view { margin: 10px 0 4px; font-size: 12.5px; color: var(--fg-muted); }
.pkps-post .table-view summary { cursor: pointer; }
.pkps-post .schematic { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 18px 22px; align-items: start; margin-bottom: 6px; }
.pkps-post .schematic-panel--wide { grid-column: 1 / -1; max-width: 420px; }
.pkps-post .panel-title { font-size: 12.5px; font-weight: 650; margin: 0 0 6px; }
.pkps-post .fig-label { fill: var(--fg); font-size: 11px; font-weight: 600; }
.pkps-post .fig-small { fill: var(--fg-muted); font-size: 10px; }
.pkps-post .fig-tiny { fill: var(--fg-muted); font-size: 9px; }
.pkps-post .q-on { fill: var(--fg); }
.pkps-post .q-off { fill: none; stroke: var(--border-strong); stroke-width: 1; }
.pkps-post .shared-band { fill: var(--bg-surface); }
.pkps-post .cell-w1 { fill: var(--w1); background: var(--w1); }
.pkps-post .cell-w2 { fill: var(--w2); background: var(--w2); }
.pkps-post .cell-w3 { fill: var(--w3); background: var(--w3); }
.pkps-post .cell-empty { fill: none; stroke: var(--border-strong); stroke-width: 1; background: transparent; box-shadow: inset 0 0 0 1px var(--border-strong); }
.pkps-post .figure-caption { max-width: 760px; margin: 14px auto 0; padding: 14px 0 18px; border-top: 1px solid var(--border); color: var(--fg-muted); font-size: 12.5px; line-height: 1.55; }
.pkps-post .figure-caption strong { color: var(--fg); }
.pkps-post .embed-figure { max-width: 760px; margin: 46px auto; }
.pkps-post .embed-figure iframe { display: block; width: 100%; height: 720px; border: 1px solid var(--border); border-radius: 4px; background: var(--bg-subtle); }
.pkps-post .table-title { max-width: 760px; margin: 40px auto 8px; font-size: 14px; font-weight: 650; line-height: 1.35; }
.pkps-post .table-wrap { max-width: 760px; width: 100%; margin: 0 auto 12px; overflow-x: auto; border-top: 1px solid var(--border-strong); border-bottom: 1px solid var(--border-strong); }
.pkps-post table { width: 100%; margin: 0; border-collapse: collapse; font-size: 13px; line-height: 1.45; }
.pkps-post th, .pkps-post td { padding: 9px 11px; text-align: left; vertical-align: top; border: 0; border-bottom: 1px solid var(--border); color: var(--fg); }
.pkps-post td.num, .pkps-post th.num { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
.pkps-post th { background: var(--bg-subtle); font-size: 11px; font-weight: 650; letter-spacing: .05em; text-transform: uppercase; }
.pkps-post tbody tr:last-child td { border-bottom: 0; }
.pkps-post tbody tr:hover td { background: color-mix(in srgb, var(--accent) 8%, transparent); }
.pkps-post .table-note { max-width: 760px; margin: 0 auto 28px; color: var(--fg-muted); font-size: 12.5px; line-height: 1.55; }
.pkps-post hr { border: 0; border-top: 1px solid var(--border); margin: 46px auto; max-width: 760px; }
.pkps-post .sources { max-width: 760px; margin: 58px auto 0; padding: 20px 0 24px; border-top: 1px solid var(--border-strong); color: var(--fg-muted); font-size: 13px; line-height: 1.6; }
.pkps-post .sources strong { color: var(--fg); text-transform: uppercase; letter-spacing: .1em; font-size: 11px; }
.pkps-post .source-list { list-style: decimal; margin: 14px 0 0; padding-left: 26px; font-size: 12.5px; line-height: 1.55; }
.pkps-post .source-list li { margin-bottom: 5px; color: var(--fg-muted); }
.pkps-post .source-list cite { font-style: italic; color: var(--fg); }
.pkps-post .citation-block { max-width: 760px; margin: 30px auto 12px; }
@media (max-width: 760px) {
  .pkps-post { font-size: 16.5px; line-height: 1.68; }
  .pkps-post h2 { margin-top: 58px; letter-spacing: -0.025em; }
  .pkps-post .figure, .pkps-post .embed-figure { margin: 36px auto; }
  .pkps-post .embed-figure iframe { height: 640px; }
  .pkps-post table { font-size: 12px; }
  .pkps-post th, .pkps-post td { padding: 8px 7px; }
}
@media (prefers-reduced-motion: reduce) {
  .pkps-post .crosshair { transition: none; }
}
</style>

<p class="bluf"><strong>Summary.</strong> PKPS (Product Kernel Perspective Space) predicts a model's benchmark score by comparing its answers with other models' answers to similar questions, so it works even when models answered different questions. On the Every Eval Ever (EEE) suite in our paper, PKPS with one answered question per task is more accurate than the sample score with eight (error 0.070 against 0.081). On HELM, one PKPS question matches four sampled ones. For missing cells, blending PKPS with low-rank matrix completion cuts error by up to 28% on EEE, and by a smaller margin on HELM that is not significant. Our Hugging Face Space now applies the method to the whole EEE store every week. It needs item-level answers, which 148 of the store's 10,450 models have.</p>

## Most of the benchmark table is empty

Running every benchmark on every model is expensive, as the EvalEval post on [evaluation costs](https://evalevalai.com/research/2026/04/29/eval-costs-bottleneck/) documents, so most cells of the model-by-benchmark table are never measured. When we wrote the paper, the [Every Eval Ever](https://evalevalai.com/projects/every-eval-ever/) (EEE) datastore held item-level results for 36 benchmarks and 165 models. Only 15% of (model, benchmark) pairs had been evaluated, and 59% of model pairs shared no benchmark at all. The store of published scores behind our Space now holds 10,450 models and 5,922 metrics across 1,572 benchmarks from 66 sources, and the 207,897 scores it models fill 0.342% of its (model, metric) cells.

People ask two versions of one question about such a table. The first is how well a model does on a task (a benchmark or one of its subsets) given a handful of its answers there, which the paper calls query-efficient evaluation. The second is how well it does with no answers there at all, which is score completion. We treat them as one problem: predict a model's score on a task from whatever answers it has given, on that task or on others.

The resource for both is the cache of answers that models gave when someone evaluated them, and such caches are often unpaired. Benchmarks gain questions, get refreshed or are subsampled to save cost, so two models scored on the same benchmark may have answered different questions, and methods that compare models question by question stop working. Most of EEE was paired when we wrote the paper: 26 of its 33 tasks had essentially identical item sets across models. The exceptions were the 7 arena-style tasks, where the average share of questions two models had in common ranged from 0.27 to 0.66, and caches subsampled to save cost add more.

## PKPS compares models by how they answer similar questions

PKPS extends our earlier Data Kernel Perspective Space ([DKPS](https://arxiv.org/abs/2605.07096)). DKPS represents a model by its answers to a shared set of questions and compares two models question by question, so it needs both to have answered the same questions.

PKPS also compares answers to different questions. For two models, it takes every pair of answers, one from each model, and counts the pair by how similar the two questions are times how similar the two answers are, using text embeddings of both (Figure 1). Classical multidimensional scaling turns these comparisons into a map with one point per model (8 dimensions in the paper), on which models that answer alike sit close together.

<figure class="figure" id="fig-pkps-schematic">
<div class="chart-title">How DKPS and PKPS compare two models that answered different questions</div>
<div class="chart-subtitle">Schematic, adapted from the paper's Figure 1. Cells are illustrative, not data.</div>
<div class="schematic-legend chart-legend" aria-label="Legend"><span class="legend-item"><span class="legend-swatch-sq cell-w3"></span>answers to the same question</span><span class="legend-item"><span class="legend-swatch-sq cell-w2"></span>similar questions (same topic)</span><span class="legend-item"><span class="legend-swatch-sq cell-w1"></span>unrelated questions</span><span class="legend-item"><span class="legend-swatch-sq cell-empty"></span>not compared</span></div>
<div class="schematic">
<div class="schematic-panel schematic-panel--wide"><div class="panel-title">(a) Who answered what</div><svg viewBox="0 0 310 118" role="img" aria-label="Model A and model B each answered about half of twelve questions in three topics; they share three questions.">
<rect class="shared-band" x="81" y="16" width="20" height="52" rx="3"/>
<rect class="shared-band" x="164" y="16" width="20" height="52" rx="3"/>
<rect class="shared-band" x="266" y="16" width="20" height="52" rx="3"/>
<text class="fig-label" x="0" y="32">Model A</text>
<rect class="q-on" x="64" y="20" width="16" height="16" rx="2"/>
<rect class="q-on" x="83" y="20" width="16" height="16" rx="2"/>
<rect class="q-off" x="102" y="20" width="16" height="16" rx="2"/>
<rect class="q-off" x="121" y="20" width="16" height="16" rx="2"/>
<rect class="q-on" x="147" y="20" width="16" height="16" rx="2"/>
<rect class="q-on" x="166" y="20" width="16" height="16" rx="2"/>
<rect class="q-off" x="185" y="20" width="16" height="16" rx="2"/>
<rect class="q-off" x="204" y="20" width="16" height="16" rx="2"/>
<rect class="q-on" x="230" y="20" width="16" height="16" rx="2"/>
<rect class="q-off" x="249" y="20" width="16" height="16" rx="2"/>
<rect class="q-on" x="268" y="20" width="16" height="16" rx="2"/>
<rect class="q-off" x="287" y="20" width="16" height="16" rx="2"/>
<text class="fig-label" x="0" y="56">Model B</text>
<rect class="q-off" x="64" y="44" width="16" height="16" rx="2"/>
<rect class="q-on" x="83" y="44" width="16" height="16" rx="2"/>
<rect class="q-on" x="102" y="44" width="16" height="16" rx="2"/>
<rect class="q-on" x="121" y="44" width="16" height="16" rx="2"/>
<rect class="q-off" x="147" y="44" width="16" height="16" rx="2"/>
<rect class="q-on" x="166" y="44" width="16" height="16" rx="2"/>
<rect class="q-on" x="185" y="44" width="16" height="16" rx="2"/>
<rect class="q-off" x="204" y="44" width="16" height="16" rx="2"/>
<rect class="q-off" x="230" y="44" width="16" height="16" rx="2"/>
<rect class="q-on" x="249" y="44" width="16" height="16" rx="2"/>
<rect class="q-on" x="268" y="44" width="16" height="16" rx="2"/>
<rect class="q-off" x="287" y="44" width="16" height="16" rx="2"/>
<text class="fig-small" x="100.5" y="84" text-anchor="middle">math</text>
<text class="fig-small" x="183.5" y="84" text-anchor="middle">code</text>
<text class="fig-small" x="266.5" y="84" text-anchor="middle">law</text>
<text class="fig-small" x="64" y="112">shaded columns: questions both models answered</text>
</svg></div>
<div class="schematic-panel"><div class="panel-title">(b) DKPS: same question only</div><svg viewBox="0 0 207 192" role="img" aria-label="DKPS: of all pairs of answers from model A and model B, only the three pairs on the same question are compared.">
<text class="fig-small" x="54" y="12">model B's answered questions &#8594;</text>
<text class="fig-small" transform="translate(24 162) rotate(-90)">model A's answered questions &#8594;</text>
<text class="fig-tiny" x="81.0" y="28" text-anchor="middle">math</text>
<text class="fig-tiny" x="48" y="54.5" text-anchor="end">math</text>
<text class="fig-tiny" x="135.5" y="28" text-anchor="middle">code</text>
<text class="fig-tiny" x="48" y="99.5" text-anchor="end">code</text>
<text class="fig-tiny" x="180.5" y="28" text-anchor="middle">law</text>
<text class="fig-tiny" x="48" y="144.5" text-anchor="end">law</text>
<rect class="cell-empty" x="54" y="34" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="73" y="34" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="92" y="34" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="118" y="34" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="137" y="34" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="163" y="34" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="182" y="34" width="16" height="16" rx="2"/>
<rect class="cell-w3" x="54" y="53" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="73" y="53" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="92" y="53" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="118" y="53" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="137" y="53" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="163" y="53" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="182" y="53" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="54" y="79" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="73" y="79" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="92" y="79" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="118" y="79" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="137" y="79" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="163" y="79" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="182" y="79" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="54" y="98" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="73" y="98" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="92" y="98" width="16" height="16" rx="2"/>
<rect class="cell-w3" x="118" y="98" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="137" y="98" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="163" y="98" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="182" y="98" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="54" y="124" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="73" y="124" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="92" y="124" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="118" y="124" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="137" y="124" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="163" y="124" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="182" y="124" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="54" y="143" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="73" y="143" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="92" y="143" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="118" y="143" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="137" y="143" width="16" height="16" rx="2"/>
<rect class="cell-empty" x="163" y="143" width="16" height="16" rx="2"/>
<rect class="cell-w3" x="182" y="143" width="16" height="16" rx="2"/>
</svg></div>
<div class="schematic-panel"><div class="panel-title">(c) PKPS: every pair, weighted</div><svg viewBox="0 0 207 192" role="img" aria-label="PKPS: every pair of answers is compared, weighted most for the same question, less for a question on the same topic, and least for a question on another topic.">
<text class="fig-small" x="54" y="12">model B's answered questions &#8594;</text>
<text class="fig-small" transform="translate(24 162) rotate(-90)">model A's answered questions &#8594;</text>
<text class="fig-tiny" x="81.0" y="28" text-anchor="middle">math</text>
<text class="fig-tiny" x="48" y="54.5" text-anchor="end">math</text>
<text class="fig-tiny" x="135.5" y="28" text-anchor="middle">code</text>
<text class="fig-tiny" x="48" y="99.5" text-anchor="end">code</text>
<text class="fig-tiny" x="180.5" y="28" text-anchor="middle">law</text>
<text class="fig-tiny" x="48" y="144.5" text-anchor="end">law</text>
<rect class="cell-w2" x="54" y="34" width="16" height="16" rx="2"/>
<rect class="cell-w2" x="73" y="34" width="16" height="16" rx="2"/>
<rect class="cell-w2" x="92" y="34" width="16" height="16" rx="2"/>
<rect class="cell-w1" x="118" y="34" width="16" height="16" rx="2"/>
<rect class="cell-w1" x="137" y="34" width="16" height="16" rx="2"/>
<rect class="cell-w1" x="163" y="34" width="16" height="16" rx="2"/>
<rect class="cell-w1" x="182" y="34" width="16" height="16" rx="2"/>
<rect class="cell-w3" x="54" y="53" width="16" height="16" rx="2"/>
<rect class="cell-w2" x="73" y="53" width="16" height="16" rx="2"/>
<rect class="cell-w2" x="92" y="53" width="16" height="16" rx="2"/>
<rect class="cell-w1" x="118" y="53" width="16" height="16" rx="2"/>
<rect class="cell-w1" x="137" y="53" width="16" height="16" rx="2"/>
<rect class="cell-w1" x="163" y="53" width="16" height="16" rx="2"/>
<rect class="cell-w1" x="182" y="53" width="16" height="16" rx="2"/>
<rect class="cell-w1" x="54" y="79" width="16" height="16" rx="2"/>
<rect class="cell-w1" x="73" y="79" width="16" height="16" rx="2"/>
<rect class="cell-w1" x="92" y="79" width="16" height="16" rx="2"/>
<rect class="cell-w2" x="118" y="79" width="16" height="16" rx="2"/>
<rect class="cell-w2" x="137" y="79" width="16" height="16" rx="2"/>
<rect class="cell-w1" x="163" y="79" width="16" height="16" rx="2"/>
<rect class="cell-w1" x="182" y="79" width="16" height="16" rx="2"/>
<rect class="cell-w1" x="54" y="98" width="16" height="16" rx="2"/>
<rect class="cell-w1" x="73" y="98" width="16" height="16" rx="2"/>
<rect class="cell-w1" x="92" y="98" width="16" height="16" rx="2"/>
<rect class="cell-w3" x="118" y="98" width="16" height="16" rx="2"/>
<rect class="cell-w2" x="137" y="98" width="16" height="16" rx="2"/>
<rect class="cell-w1" x="163" y="98" width="16" height="16" rx="2"/>
<rect class="cell-w1" x="182" y="98" width="16" height="16" rx="2"/>
<rect class="cell-w1" x="54" y="124" width="16" height="16" rx="2"/>
<rect class="cell-w1" x="73" y="124" width="16" height="16" rx="2"/>
<rect class="cell-w1" x="92" y="124" width="16" height="16" rx="2"/>
<rect class="cell-w1" x="118" y="124" width="16" height="16" rx="2"/>
<rect class="cell-w1" x="137" y="124" width="16" height="16" rx="2"/>
<rect class="cell-w2" x="163" y="124" width="16" height="16" rx="2"/>
<rect class="cell-w2" x="182" y="124" width="16" height="16" rx="2"/>
<rect class="cell-w1" x="54" y="143" width="16" height="16" rx="2"/>
<rect class="cell-w1" x="73" y="143" width="16" height="16" rx="2"/>
<rect class="cell-w1" x="92" y="143" width="16" height="16" rx="2"/>
<rect class="cell-w1" x="118" y="143" width="16" height="16" rx="2"/>
<rect class="cell-w1" x="137" y="143" width="16" height="16" rx="2"/>
<rect class="cell-w2" x="163" y="143" width="16" height="16" rx="2"/>
<rect class="cell-w3" x="182" y="143" width="16" height="16" rx="2"/>
</svg></div>
</div>
<figcaption class="figure-caption"><strong>Figure 1.</strong> Two models answered different questions from three topics and share three of them (a). DKPS compares only the answers both models gave to the same question (b). PKPS compares every pair of answers and weights each pair by how similar the two questions are, darker meaning more weight (c); that weight then multiplies how similar the two answers are. Redrawn and simplified from Figure 1 of Helm et al. (2026); the cells illustrate the idea and are not data. Source: arXiv 2611.03614, Figure 1.</figcaption>
</figure>

To predict a score, we place all models on the map together without using any scores. The prediction for a target model is the distance-weighted average score of its five nearest neighbors among the reference models evaluated on the task, and all models from the target's developer are left out of that average. A model that has answered nothing on the task is placed from its answers to other tasks, so the same machinery handles score completion.

We blend PKPS with a second estimate. When a few of the model's answers on the task exist, the partner is the sample score, the model's average score on the questions it answered. When none exist, the partner is low-rank matrix completion (LRMC), which fills missing cells of the score table from the observed scores alone, following [BenchPress](https://arxiv.org/abs/2606.24020). Blend weights are chosen on held-out data.

The paper also proves two guarantees. If the questions that different models answered are similar enough on average and the comparison matrix has a spectral gap, the estimated positions concentrate around the positions the models would have with unlimited answers. And if the bandwidth, which sets how fast the weight falls as questions grow less alike, is chosen by cross-validation, PKPS is at least as accurate as DKPS once the cohort of models is large. The theorems analyze a sample-split estimator with a guard that moves the bandwidth away from DKPS only when the validation gain clearly exceeds its noise, which differs from the implementation we run. Adding the guard to our implementation changed error by 0.001 on average and by at most 0.004.

PKPS is cheap to run. The paper embeds questions and answers with gemini-embedding-001, using one sampled answer per model and question, and embedding the whole EEE suite took about 11M tokens, about 13 minutes and under $2.

## One answered question can beat eight sampled ones

Error here is the mean absolute difference between a predicted score and the score from the task's full run, on a 0 to 1 scale, averaged over 16 seeds. On the paper's EEE suite of 16 tasks, PKPS with one question per task has an error of 0.070. The sample score has 0.224 with one question and still 0.081 with eight (Table 1).

HELM shows a smaller gain. At one question PKPS has an error of 0.137, or 0.126 when blended with the sample score, against 0.292 for the sample score, and it is better on all 18 tasks (Wilcoxon p = 8 × 10⁻⁶). One PKPS question there matches four sampled ones, so the eightfold saving we headline in the paper is an EEE result. On HELM the sample score also overtakes PKPS as the budget grows and its own noise falls.

<div class="table-title"><strong>Table 1.</strong> Error with one answered question per task (mean absolute error, 0 to 1 scale; lower is better)</div>
<div class="table-wrap" role="region" aria-label="Table 1: error with one answered question per task" tabindex="0">
<table>
<thead><tr><th>Collection</th><th class="num">Sample score</th><th class="num">Sample score + LRMC</th><th class="num">PKPS</th></tr></thead>
<tbody>
<tr><td>HELM, 18 tasks (paper)</td><td class="num">0.292</td><td class="num">0.107</td><td class="num">0.137</td></tr>
<tr><td>EEE, 16 tasks (paper)</td><td class="num">0.224</td><td class="num">0.073</td><td class="num">0.070</td></tr>
<tr><td>Open LLM Leaderboard v1, 16 tasks (added in review)</td><td class="num">0.387</td><td class="num">0.102</td><td class="num">0.079</td></tr>
<tr><td>Live EEE store, Space build of 30 November 2026</td><td class="num">0.2213</td><td class="num">0.1454</td><td class="num">0.0722</td></tr>
</tbody>
</table>
</div>
<p class="table-note">Errors are against the score from each task's full run. The HELM and EEE rows average 16 seeds and use the paper's linear answer kernel on gemini-embedding-001 embeddings; their Sample score + LRMC column comes from runs added during review, in which PKPS alone scored 0.136 on HELM. The Open LLM Leaderboard row (367 models, 16 seeds) uses the correctness kernel. The live row averages 3 seeds over 1,055 (model, task) cells and uses the Space's hybrid kernel on EmbeddingGemma-2 embeddings. Rows differ in models, tasks and kernels, so compare methods within a row. Sources: arXiv 2611.03614; OpenReview forum 7ChRYhe6kG; Space <code>results.json</code>.</p>

For missing cells, where the model has answered nothing on the task, we blend PKPS with LRMC. On EEE the blend beats LRMC in every setting we ran, including the full cohort of models, where error falls from 0.096 to 0.069 (the 28% we headline in the paper and its largest gain; p = 3 × 10⁻⁵, better on every task). On HELM's full cohort the error goes from 0.105 to 0.100, a difference that is not significant (better on 9 of 18 tasks).

### Results added since the preprint

We ran further experiments during review and posted them on the paper's [OpenReview forum](https://openreview.net/forum?id=7ChRYhe6kG). Against stronger score-only baselines, LRMC blended with the sample score is a strong competitor, especially on HELM, where at one question it reaches 0.107 against 0.136 for PKPS alone in the same runs. Adding PKPS to that blend never hurt, and it helped most on EEE at small budgets (0.073 to 0.065 at one question).

The result does not hinge on one embedding model. Across four frontier embedders and eight small open ones (8M to 600M parameters), PKPS beat the sample score and DKPS at every budget, with an error of 0.068 to 0.101 at one question and 0.059 to 0.067 at eight. A correctness kernel, which compares two answers only by whether each was graded correct and needs no answer embedding, reached 0.071 at one question and was the most accurate from two questions upward (0.059 at two, 0.044 at eight).

On a larger collection, the [Open LLM Leaderboard](https://huggingface.co/spaces/open-llm-leaderboard-old/open_llm_leaderboard) v1 (367 models from 150 families, 16 tasks), PKPS with the correctness kernel was the most accurate method at one and two questions (0.079 at one question, against 0.102 for LRMC plus the sample score and 0.387 for the sample score alone) and matched DKPS at eight (0.044 against 0.045).

When each model's questions were skewed toward hard or easy items, methods that read a model's level from its own scores degraded sharply, and LRMC plus the sample score went from 0.092 under uniform sampling to 0.184 on HELM at two questions. PKPS moved from 0.125 to 0.132 on HELM and from 0.065 to 0.090 on EEE, and adding PKPS brought LRMC plus the sample score back to 0.131 on HELM and 0.091 on EEE.

## The Space applies PKPS to the whole Every Eval Ever store

Our Hugging Face Space, [evaleval/eee-score-prediction](https://huggingface.co/spaces/evaleval/eee-score-prediction), applies the paper's completion protocol to the whole EEE store at two levels: all published scores, and item-level answers where they exist. A weekly job rebuilds it, and models, benchmarks and metrics carry the same names as on [Evaluation Cards](https://evalcards.evalevalai.com). The Space goes beyond the paper. It adds an ability term, 90% intervals and pooling across sources, embeds text with EmbeddingGemma-2 instead of gemini-embedding-001, and is validated on the store's real gaps instead of masked dense blocks, so its numbers are not the paper's. The numbers below come from the build of 30 November 2026.

<figure class="embed-figure">
<iframe src="https://evaleval-eee-score-prediction.static.hf.space/index.html" loading="lazy" title="EEE Score Prediction: measured and predicted scores for the Every Eval Ever store"></iframe>
<figcaption class="figure-caption"><strong>The Space, live.</strong> The embedded page is rebuilt every week, so it can differ from the numbers in this post, which come from the build of 30 November 2026 (commit e6e0bc30). If the frame does not load, open <a href="https://huggingface.co/spaces/evaleval/eee-score-prediction">evaleval/eee-score-prediction</a> on Hugging Face. Source: Hugging Face Space evaleval/eee-score-prediction.</figcaption>
</figure>

The whole-store estimate has four parts. Each model gets one ability, a single number shared by all its metrics, which each metric maps to its own scale with an intercept and a slope, in place of the paper's two-way bias (model mean plus task mean). Rank-2 LRMC, the BenchPress method, fills in what the ability term leaves unexplained. For models on the PKPS map, PKPS adds an estimate from the five nearest models, and one weight chosen on held-out scores blends it with LRMC.

Validation hides each model's scores on one benchmark together, across splits, metrics and sources, in five folds: 166,287 held-out scores from 37,733 model-benchmark pairs. On metrics with a fixed range, in points out of 100, mean absolute error falls from 13.287 for the training mean to 9.356 for the ability term and 9.462 for LRMC, and the blend reaches 9.26, against 10.127 for the paper's two-way-bias formulation. On the 148 models with answer coordinates (31,259 held-out scores), PKPS alone beats the other two parts, with a standardized error (in units of each metric's standard deviation) of 0.6515 against 0.7169 for LRMC and 0.661 for the ability term, and the blend reaches 0.6403.

Those coordinates come from the answer-level data: 849 runs from 148 models on 47 tasks (44 with enough models) in 8 suites, with 42,509 pooled answers, at most 32 per model and task. The Space compares answers with a hybrid kernel that uses both their EmbeddingGemma-2 text embeddings and their per-question scores. On these answers we repeated the paper's few-question experiment over 1,055 (model, task) cells and 3 seeds (Figure 2). With one question, the blend of PKPS and the sample score has an error of 0.0705 and PKPS alone 0.0722, against 0.1454 for the sample score plus LRMC, 0.1476 for regularized Rasch IRT and 0.2213 for the sample score. PKPS alone flattens out, reaching 0.0544 at 32 questions where the sample score gets to 0.0418, while the blend keeps improving to 0.0369.

<figure class="figure" id="fig-live-qe">
<div class="chart-title">Error against the number of questions answered, live Every Eval Ever store</div>
<div class="chart-subtitle">Mean absolute error on a 0 to 1 score scale, 1,055 (model, task) cells, 3 seeds, build of 30 November 2026</div>
<div class="chart-legend" aria-label="Legend">
<span class="legend-item"><span class="legend-line" style="--series:var(--s1);"></span>PKPS blended with sample score</span>
<span class="legend-item"><span class="legend-line" style="--series:var(--s2);"></span>PKPS alone</span>
<span class="legend-item"><span class="legend-line" style="--series:var(--s3);"></span>Sample score + LRMC</span>
<span class="legend-item"><span class="legend-line" style="--series:var(--s4);"></span>Rasch IRT (regularized)</span>
<span class="legend-item"><span class="legend-line" style="--series:var(--s5);"></span>Sample score</span>
</div>
<div class="line-chart" data-chart="qe">
<svg viewBox="0 0 720 330" role="img" aria-label="Line chart of mean absolute error against questions answered per task (1 to 32). With one question the PKPS blend has error 0.0705 and PKPS alone 0.0722, against 0.1454 for sample score plus LRMC, 0.1476 for Rasch IRT and 0.2213 for the sample score. At 32 questions PKPS alone is at 0.0544 and the other four lie between 0.0369 and 0.0418.">
<line class="axis-line" x1="58" x2="616" y1="280.0" y2="280.0"/>
<text class="tick" x="50" y="284.0" text-anchor="end">0</text>
<line class="grid-line" x1="58" x2="616" y1="226.8" y2="226.8"/>
<text class="tick" x="50" y="230.8" text-anchor="end">0.05</text>
<line class="grid-line" x1="58" x2="616" y1="173.6" y2="173.6"/>
<text class="tick" x="50" y="177.6" text-anchor="end">0.10</text>
<line class="grid-line" x1="58" x2="616" y1="120.4" y2="120.4"/>
<text class="tick" x="50" y="124.4" text-anchor="end">0.15</text>
<line class="grid-line" x1="58" x2="616" y1="67.2" y2="67.2"/>
<text class="tick" x="50" y="71.2" text-anchor="end">0.20</text>
<line class="grid-line" x1="58" x2="616" y1="14.0" y2="14.0"/>
<text class="tick" x="50" y="18.0" text-anchor="end">0.25</text>
<line class="tick-mark" x1="58.0" x2="58.0" y1="280" y2="285"/>
<text class="tick" x="58.0" y="299" text-anchor="middle">1</text>
<line class="tick-mark" x1="169.6" x2="169.6" y1="280" y2="285"/>
<text class="tick" x="169.6" y="299" text-anchor="middle">2</text>
<line class="tick-mark" x1="281.2" x2="281.2" y1="280" y2="285"/>
<text class="tick" x="281.2" y="299" text-anchor="middle">4</text>
<line class="tick-mark" x1="392.8" x2="392.8" y1="280" y2="285"/>
<text class="tick" x="392.8" y="299" text-anchor="middle">8</text>
<line class="tick-mark" x1="504.4" x2="504.4" y1="280" y2="285"/>
<text class="tick" x="504.4" y="299" text-anchor="middle">16</text>
<line class="tick-mark" x1="616.0" x2="616.0" y1="280" y2="285"/>
<text class="tick" x="616.0" y="299" text-anchor="middle">32</text>
<text class="axis-title" x="337.0" y="324" text-anchor="middle">Questions answered per task (log scale)</text>
<text class="axis-title" transform="translate(14 147.0) rotate(-90)" text-anchor="middle">Mean absolute error</text>
<line class="crosshair" x1="58" x2="58" y1="14" y2="280" style="opacity:0"/>
<g class="series" data-key="sample" style="--series:var(--s5);">
<polyline class="series-line" points="58.0,44.5 169.6,108.2 281.2,154.4 392.8,193.2 504.4,217.5 616.0,235.5"/>
<circle class="series-dot" cx="58.0" cy="44.5" r="4"/>
<circle class="series-dot" cx="169.6" cy="108.2" r="4"/>
<circle class="series-dot" cx="281.2" cy="154.4" r="4"/>
<circle class="series-dot" cx="392.8" cy="193.2" r="4"/>
<circle class="series-dot" cx="504.4" cy="217.5" r="4"/>
<circle class="series-dot" cx="616.0" cy="235.5" r="4"/>
</g>
<g class="series" data-key="irt" style="--series:var(--s4);">
<polyline class="series-line" points="58.0,123.0 169.6,153.8 281.2,175.4 392.8,201.3 504.4,222.7 616.0,240.0"/>
<circle class="series-dot" cx="58.0" cy="123.0" r="4"/>
<circle class="series-dot" cx="169.6" cy="153.8" r="4"/>
<circle class="series-dot" cx="281.2" cy="175.4" r="4"/>
<circle class="series-dot" cx="392.8" cy="201.3" r="4"/>
<circle class="series-dot" cx="504.4" cy="222.7" r="4"/>
<circle class="series-dot" cx="616.0" cy="240.0" r="4"/>
</g>
<g class="series" data-key="sample_lrmc" style="--series:var(--s3);">
<polyline class="series-line" points="58.0,125.3 169.6,154.9 281.2,181.6 392.8,207.4 504.4,226.5 616.0,238.4"/>
<circle class="series-dot" cx="58.0" cy="125.3" r="4"/>
<circle class="series-dot" cx="169.6" cy="154.9" r="4"/>
<circle class="series-dot" cx="281.2" cy="181.6" r="4"/>
<circle class="series-dot" cx="392.8" cy="207.4" r="4"/>
<circle class="series-dot" cx="504.4" cy="226.5" r="4"/>
<circle class="series-dot" cx="616.0" cy="238.4" r="4"/>
</g>
<g class="series" data-key="pkps" style="--series:var(--s2);">
<polyline class="series-line" points="58.0,203.2 169.6,212.9 281.2,213.1 392.8,221.5 504.4,218.8 616.0,222.1"/>
<circle class="series-dot" cx="58.0" cy="203.2" r="4"/>
<circle class="series-dot" cx="169.6" cy="212.9" r="4"/>
<circle class="series-dot" cx="281.2" cy="213.1" r="4"/>
<circle class="series-dot" cx="392.8" cy="221.5" r="4"/>
<circle class="series-dot" cx="504.4" cy="218.8" r="4"/>
<circle class="series-dot" cx="616.0" cy="222.1" r="4"/>
</g>
<g class="series" data-key="ens" style="--series:var(--s1);">
<polyline class="series-line" points="58.0,205.0 169.6,215.4 281.2,216.8 392.8,228.0 504.4,232.1 616.0,240.7"/>
<circle class="series-dot" cx="58.0" cy="205.0" r="4"/>
<circle class="series-dot" cx="169.6" cy="215.4" r="4"/>
<circle class="series-dot" cx="281.2" cy="216.8" r="4"/>
<circle class="series-dot" cx="392.8" cy="228.0" r="4"/>
<circle class="series-dot" cx="504.4" cy="232.1" r="4"/>
<circle class="series-dot" cx="616.0" cy="240.7" r="4"/>
</g>
<text class="direct-label" x="66.0" y="35.5">Sample score</text>
<text class="direct-label" x="625.0" y="226.1">PKPS alone</text>
<rect class="hover-col" x="38.0" y="14" width="111.6" height="266" data-x="58.0" data-m="1" data-vals="ens=0.0705;pkps=0.0722;sample_lrmc=0.1454;irt=0.1476;sample=0.2213" tabindex="0" aria-label="1 question: PKPS blended with sample score 0.0705, PKPS alone 0.0722, Sample score + LRMC 0.1454, Rasch IRT (regularized) 0.1476, Sample score 0.2213"/>
<rect class="hover-col" x="113.8" y="14" width="111.6" height="266" data-x="169.6" data-m="2" data-vals="ens=0.0607;pkps=0.0631;sample_lrmc=0.1176;irt=0.1186;sample=0.1615" tabindex="0" aria-label="2 questions: PKPS blended with sample score 0.0607, PKPS alone 0.0631, Sample score + LRMC 0.1176, Rasch IRT (regularized) 0.1186, Sample score 0.1615"/>
<rect class="hover-col" x="225.4" y="14" width="111.6" height="266" data-x="281.2" data-m="4" data-vals="ens=0.0594;pkps=0.0629;sample_lrmc=0.0925;irt=0.0983;sample=0.118" tabindex="0" aria-label="4 questions: PKPS blended with sample score 0.0594, PKPS alone 0.0629, Sample score + LRMC 0.0925, Rasch IRT (regularized) 0.0983, Sample score 0.118"/>
<rect class="hover-col" x="337.0" y="14" width="111.6" height="266" data-x="392.8" data-m="8" data-vals="ens=0.0489;pkps=0.055;sample_lrmc=0.0682;irt=0.074;sample=0.0816" tabindex="0" aria-label="8 questions: PKPS blended with sample score 0.0489, PKPS alone 0.055, Sample score + LRMC 0.0682, Rasch IRT (regularized) 0.074, Sample score 0.0816"/>
<rect class="hover-col" x="448.6" y="14" width="111.6" height="266" data-x="504.4" data-m="16" data-vals="ens=0.045;pkps=0.0575;sample_lrmc=0.0503;irt=0.0539;sample=0.0587" tabindex="0" aria-label="16 questions: PKPS blended with sample score 0.045, PKPS alone 0.0575, Sample score + LRMC 0.0503, Rasch IRT (regularized) 0.0539, Sample score 0.0587"/>
<rect class="hover-col" x="560.2" y="14" width="111.6" height="266" data-x="616.0" data-m="32" data-vals="ens=0.0369;pkps=0.0544;sample_lrmc=0.0391;irt=0.0376;sample=0.0418" tabindex="0" aria-label="32 questions: PKPS blended with sample score 0.0369, PKPS alone 0.0544, Sample score + LRMC 0.0391, Rasch IRT (regularized) 0.0376, Sample score 0.0418"/>
</svg>
<div class="chart-tooltip" role="status" aria-live="polite" hidden></div>
</div>
<details class="table-view"><summary>Show the data as a table</summary>
<div class="table-wrap"><table><thead><tr><th>Questions</th><th>PKPS blended with sample score</th><th>PKPS alone</th><th>Sample score + LRMC</th><th>Rasch IRT (regularized)</th><th>Sample score</th></tr></thead><tbody>
<tr><td>1</td><td>0.0705 ± 0.0036</td><td>0.0722 ± 0.0039</td><td>0.1454 ± 0.0010</td><td>0.1476 ± 0.0039</td><td>0.2213 ± 0.0050</td></tr>
<tr><td>2</td><td>0.0607 ± 0.0010</td><td>0.0631 ± 0.0012</td><td>0.1176 ± 0.0012</td><td>0.1186 ± 0.0025</td><td>0.1615 ± 0.0039</td></tr>
<tr><td>4</td><td>0.0594 ± 0.0029</td><td>0.0629 ± 0.0025</td><td>0.0925 ± 0.0023</td><td>0.0983 ± 0.0029</td><td>0.1180 ± 0.0033</td></tr>
<tr><td>8</td><td>0.0489 ± 0.0004</td><td>0.0550 ± 0.0004</td><td>0.0682 ± 0.0007</td><td>0.0740 ± 0.0008</td><td>0.0816 ± 0.0008</td></tr>
<tr><td>16</td><td>0.0450 ± 0.0008</td><td>0.0575 ± 0.0007</td><td>0.0503 ± 0.0008</td><td>0.0539 ± 0.0005</td><td>0.0587 ± 0.0003</td></tr>
<tr><td>32</td><td>0.0369 ± 0.0000</td><td>0.0544 ± 0.0000</td><td>0.0391 ± 0.0005</td><td>0.0376 ± 0.0000</td><td>0.0418 ± 0.0000</td></tr>
</tbody></table></div>
<p class="table-note">Mean absolute error ± standard error over the 3 seeds. At 32 questions every seed uses all 32 pooled answers, so only the random start of LRMC varies. Source: <code>cv.qe.curves</code> in the Space's <code>data/results.json</code>, build e6e0bc30.</p>
</details>
<figcaption class="figure-caption"><strong>Figure 2.</strong> Error in predicting a model's full-run score on a task from its answers to 1 to 32 of the task's questions, on the live store's answer-level data. With one question, both PKPS lines have about half the error of the best score-only method; by 32 questions every other method in the chart is below PKPS alone. The blend combines PKPS with the sample score, as in the paper. Standard errors over the 3 seeds are at most 0.005 (see the table view). Source: Space <code>results.json</code> (<code>cv.qe.curves</code>), build of 30 November 2026.</figcaption>
</figure>

For missing cells at the answer level, PKPS's edge over LRMC is small. Across 5 folds (350 model-suite pairs, 1,200 held-out scores), the error is 0.1337 for the task mean, 0.0587 for LRMC, 0.0572 for PKPS and 0.0564 for the blend. PKPS beats LRMC in 5 of 7 suites but not on arcadia-impact (0.0574 against 0.051) or math-mc (0.0477 against 0.0414), and the Space reports no uncertainty for these completion errors.

Estimates come with 90% intervals, which covered 90.1% of held-out scores in validation. That coverage holds on average over a benchmark's models, not for each model separately. On 3,320 held-out pairs measured by more than one source, pooling the sources cut error from 7.15 to 5.21 points and interval width from 31.4 to 27.0 points, at 91.1% coverage. Evidence from the same source matters most. Where a held-out score could lean on the model's other scores from the same source, the blend's error was 7.57 points (training mean 11.91), and where only other sources connected it, 13.44 (training mean 16.69).

On the page, readers can browse measured and predicted scores by benchmark or by model, explore the map of how similarly models answer, check the validation diagnostics and read the curation log of every change made to the source data.

## PKPS needs graded answers, and real gaps are harder than random ones

PKPS needs item-level data, meaning a model's answers to specific questions, and the Space's hybrid kernel also needs each answer's score. Benchmark scores alone are not enough. In the 30 November build, 148 of the store's 10,450 models have answer coordinates, and EEE holds item-level files for 1,042 runs (36 of its 89 benchmark directories, 165 of its 6,917 model directories) against 11,569 aggregate result files. Every other model gets the ability term and LRMC only. Placing a new model with PKPS therefore means running it on a sample of questions and grading its answers.

Many tasks in the paper's suites are sub-tasks of one benchmark (18 HELM tasks from 4 parents, 16 EEE tasks from 5), so masking cells at random leaves a model's sibling sub-tasks visible to the completion methods. The Space's validation hides whole benchmarks instead. In a run added during review, we hid every sub-task of one parent benchmark for each target model, at matched coverage, and errors rose for every method. On HELM at 50% coverage, LRMC went from 0.106 under random masking to 0.133 and its blend with PKPS from 0.099 to 0.124, and on EEE from 0.090 to 0.095 and from 0.068 to 0.073. Adding PKPS helped about as much as under uniform masking. These are averages over 16 seeds, reported without intervals, on 4 parent benchmarks in HELM and 5 in EEE.

Real gaps are not random either. The paper masks cells uniformly, but which models get evaluated on which benchmarks depends on the developer, the release date and the expected performance. The Space's stress test hides the strongest fifth of models on 294 benchmarks at once (35,617 scores). Error rises to 14.92 points with a bias of -12.98 points (15.47 and -14.59 for the paper's formulation), so estimates for a benchmark's strongest models undershoot toward the average.

Sources also disagree. In 2,477 cases where one model has the same bounded metric from two sources (486 models, 84 metrics), 20.3% agree to within 0.05 points, the median gap is 1.97 points (3.15 when the two differ at all) and 29.1% differ by more than 5 points. A Space estimate is therefore an estimate for one source, and it does not predict the number on a developer's model card.

In this build, question similarity does not reweight answers. The current answer-level fit selects the constant question kernel (bandwidth infinity, on a grid from 0.03 to 3 plus infinity), so every pair of answers counts the same however unalike the questions are. That is one build's choice: the bandwidth is selected on observed scores and may change from week to week. In our review-period experiments, the constant kernel was about as good as the best bandwidth at small budgets with the linear answer kernel, while with the correctness kernel intermediate bandwidths beat both the constant kernel and DKPS at every budget (our response reports this without a table).

PKPS also assumes that scoring is deterministic. Scores from an LLM judge are stochastic, and we have not covered them yet.

## Uploaded answers let the Space place more models

<div class="callout"><strong>Publish your answers to Every Eval Ever.</strong> The workflow we suggest is short: keep the answers and per-answer scores from every evaluation you run, fit PKPS on that cache, and predict with a simple regression on the map, blended with the sample score when you have one. As a shared cache grows, each upload improves the map. Each run uploaded to <a href="https://huggingface.co/datasets/evaleval/EEE_datastore">EEE</a> as item-level samples, with question text, answer text and per-question scores, lets the Space place another model, and the Space links to EEE for submitting missing sources. The code is in the Space under <code>pipeline/pkps_lite</code> (MIT license), the subset of the <a href="https://github.com/hhelm10/dkps/tree/pkps">hhelm10/dkps</a> pkps branch that the Space needs. <span class="evidence-needed">[EVIDENCE NEEDED: evaleval/eee-pkps-embeddings made public, so the embeddings and pooled answers can be linked]</span></div>

<div class="sources">
<strong>Sources</strong>
<ol class="source-list">
<li>Liang et al. (2023). <cite>Holistic Evaluation of Language Models</cite>. TMLR. <a href="https://arxiv.org/abs/2211.09110">arXiv:2211.09110</a>.</li>
<li>Beeching et al. (2023). <cite>Open LLM Leaderboard (2023 to 2024)</cite>. Hugging Face. <a href="https://huggingface.co/spaces/open-llm-leaderboard-old/open_llm_leaderboard">huggingface.co/spaces/open-llm-leaderboard-old</a>.</li>
<li>Batzner et al. (2026). <cite>Every Eval Ever: A Unifying Schema and Community Repository for AI Evaluation Results</cite>. <a href="https://arxiv.org/abs/2606.14516">arXiv:2606.14516</a>. Dataset: <a href="https://huggingface.co/datasets/evaleval/EEE_datastore">evaleval/EEE_datastore</a>.</li>
<li>Ghosh, Mai, Channing and Choshen (2026). <cite>AI evals are becoming the new compute bottleneck</cite>. <a href="https://evalevalai.com/research/2026/04/29/eval-costs-bottleneck/">EvalEval Coalition Blog</a>.</li>
<li>Helm, Johnson and Priebe (2026). <cite>Query-efficient model evaluation using cached responses</cite>. <a href="https://arxiv.org/abs/2605.07096">arXiv:2605.07096</a>.</li>
<li>Zeng and Papailiopoulos (2026). <cite>You don't need to run every eval</cite> (BenchPress). <a href="https://arxiv.org/abs/2606.24020">arXiv:2606.24020</a>.</li>
<li>Helm, Ghosh, Johnson and Priebe (2026). <cite>Benchmark Prediction with Sparse and Unpaired Cached Responses</cite>. <a href="https://arxiv.org/abs/2611.03614">arXiv:2611.03614</a>.</li>
<li>Helm, Ghosh, Johnson and Priebe (2026). Author responses with added experiments. <a href="https://openreview.net/forum?id=7ChRYhe6kG">OpenReview forum 7ChRYhe6kG</a>.</li>
<li>EvalEval Coalition (2026). <cite>EEE Score Prediction</cite>, Hugging Face Space, build of 30 November 2026 (commit e6e0bc30). <a href="https://huggingface.co/spaces/evaleval/eee-score-prediction">evaleval/eee-score-prediction</a>.</li>
</ol>
</div>

<script>
(function () {
  var names = { ens: 'PKPS blended with sample score', pkps: 'PKPS alone', sample_lrmc: 'Sample score + LRMC', irt: 'Rasch IRT (regularized)', sample: 'Sample score' };
  var slots = { ens: 's1', pkps: 's2', sample_lrmc: 's3', irt: 's4', sample: 's5' };
  function init() {
    Array.prototype.forEach.call(document.querySelectorAll('.pkps-post .line-chart'), function (chart) {
      var svg = chart.querySelector('svg');
      var tip = chart.querySelector('.chart-tooltip');
      var cross = svg.querySelector('.crosshair');
      if (!svg || !tip || !cross) return;
      function show(rect) {
        var x = parseFloat(rect.getAttribute('data-x'));
        var m = rect.getAttribute('data-m');
        cross.setAttribute('x1', x);
        cross.setAttribute('x2', x);
        cross.style.opacity = 1;
        var rows = rect.getAttribute('data-vals').split(';').map(function (p) {
          var kv = p.split('=');
          return { k: kv[0], v: parseFloat(kv[1]) };
        }).sort(function (a, b) { return a.v - b.v; });
        tip.innerHTML = '<div class="tt-head">' + m + (m === '1' ? ' question' : ' questions') + '</div>' + rows.map(function (r) {
          return '<div class="tt-row"><span class="tt-key" style="--series:var(--' + slots[r.k] + ')"></span><span class="tt-name">' + names[r.k] + '</span><span class="tt-val">' + r.v.toFixed(4) + '</span></div>';
        }).join('');
        tip.hidden = false;
        var vb = svg.viewBox.baseVal;
        var scale = svg.getBoundingClientRect().width / vb.width;
        var px = x * scale;
        var cw = chart.getBoundingClientRect().width;
        var tw = tip.offsetWidth;
        var left = (px + 14 + tw > cw) ? px - 14 - tw : px + 14;
        tip.style.left = Math.max(0, left) + 'px';
      }
      function hide() {
        tip.hidden = true;
        cross.style.opacity = 0;
      }
      Array.prototype.forEach.call(svg.querySelectorAll('.hover-col'), function (r) {
        r.addEventListener('mouseenter', function () { show(r); });
        r.addEventListener('focus', function () { show(r); });
        r.addEventListener('mouseleave', hide);
        r.addEventListener('blur', hide);
      });
    });
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
</script>

<hr>

<div class="citation-block">
<span class="citation-label">BibTeX Citation · Blog Post</span>
<pre><code>{% raw %}@misc{helm2026pkpsblog,
  author       = {Helm, Hayden and Ghosh, Avijit and Johnson, Ben and Priebe, Carey},
  title        = {A few cached answers can stand in for a benchmark run},
  year         = {2026},
  month        = dec,
  howpublished = {EvalEval Coalition Blog},
  url          = {https://evalevalai.com/research/2026/12/01/predicting-benchmark-scores-pkps/}
}{% endraw %}</code></pre>
</div>

<div class="citation-block">
<span class="citation-label">BibTeX Citation · Paper</span>
<pre><code>{% raw %}@misc{helm2026benchmark,
  title         = {Benchmark Prediction with Sparse and Unpaired Cached Responses},
  author        = {Helm, Hayden and Ghosh, Avijit and Johnson, Ben and Priebe, Carey},
  year          = {2026},
  eprint        = {2611.03614},
  archivePrefix = {arXiv}
}{% endraw %}</code></pre>
</div>

</div>
