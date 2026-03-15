# Active Team
mission: Architectural state of cybertemplate repo + data agent perspectives on final analysis push workflows
locked: 2026-03-10 session start

## Agents
- lead: research-analyst
- specialist: data-engineer
- specialist: data-scientist
- specialist: statistical-analysis-subagent
- specialist: data-analyst
- support: knowledge-synthesizer

## Sequence
research-analyst → data-engineer → [data-scientist ∥ statistical-analysis-subagent] → data-analyst → knowledge-synthesizer

## Steps
1. research-analyst: Map full repo architectural state — RUN history, data files, pipeline status, gaps, what's done vs pending → outputs structured state brief
2. data-engineer: Define pipeline workflow for STAT inputs — how data flows from RE_CURATE/evidence_tiers into STAT phase, what transformations are needed, SLA and quality gates
3. data-scientist + statistical-analysis-subagent (parallel): Statistical workflow design — H1-H5 test battery design, pre-registration plan, Bayesian complements, effect sizes; forensic stat engine specifics
4. data-analyst: Evidence quality metrics + publication-ready dashboard outputs — tier distribution, hypothesis coverage, what visualizations the final report needs
5. knowledge-synthesizer: Synthesize all perspectives into docs/FINAL_PUSH_WORKFLOW.md — unified workflow doc with each agent's section, handoff notes, and next steps

## Success
docs/FINAL_PUSH_WORKFLOW.md exists with: (a) architectural state snapshot, (b) one section per data agent with their workflow perspective, (c) unified final push sequence with clear inputs/outputs at each step
