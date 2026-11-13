---
layout: base.njk
title: About
description: Local Agent Bench is an independent, reproducible benchmark of local LLMs on agent tool-calling.
---
# About

Local Agent Bench answers one practical question: **which local LLMs actually work for agents on the GPU you own?**

Most leaderboards measure chat quality or knowledge. Agents need something else. They need valid JSON, the right tool, multi-step plans that hold together, and resistance to instructions hidden in tool output. We test those directly with a fixed, open harness (Hermes Agent plus an MCP mock tools server) and rank the results by VRAM tier: 8, 16 and 24 GB.

## Principles
- **Real runs only.** No estimates and no placeholder numbers.
- **Reproducible.** Every result includes model hashes, engine versions, settings and a full trace. See [Methodology](/methodology/).
- **Independent.** Sponsorship never changes a score. See [Sponsor](/sponsor/).
- **Affiliate links.** Some links (RunPod, beehiiv) are affiliate links; we may earn credits or commission if you sign up. They never affect rankings.

## Contact
Questions, corrections or sponsorship: [hola@localagentbench.com](mailto:hola@localagentbench.com).
