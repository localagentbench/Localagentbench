---
layout: base.njk
title: Sponsor
description: Become a founding sponsor of Local Agent Bench. Sponsored placements never affect scores or rankings.
---
# Sponsor Local Agent Bench

<p class="lead">Reach developers and tinkerers who run local AI agents on their own GPUs and Macs.</p>

## Who reads it
People benchmarking local LLMs (Ollama, Q4_K_M) for agent tool-calling, by VRAM and hardware tier — currently RTX 3090 and Mac M2 16GB, with more coming. They're actively choosing **hardware, cloud GPUs and inference tools**.

## Founding sponsors, honestly
Local Agent Bench launched on October 21, 2026. The audience is just getting started, so we don't quote numbers we don't have. Early sponsors get **launch pricing locked in**, and we share **live stats on request** (Cloudflare Web Analytics + Beehiiv).

## Packages <span class="badge">{{ sponsorPackages.status }}</span>

<table class="lb">
<thead><tr><th>Package</th><th>What you get</th><th>Price</th></tr></thead>
<tbody>
{%- for p in sponsorPackages.packages %}
<tr><td><strong>{{ p.name }}</strong></td><td>{{ p.details }}</td><td class="n">{{ p.price }} {{ sponsorPackages.currency }} / {{ p.unit }}</td></tr>
{%- endfor %}
</tbody>
</table>

## Good fit
GPU clouds · inference tools · hardware and mini-PC sellers · agent frameworks.

## Independence
- Sponsored placements **never affect scores or rankings**; the [methodology](/methodology/) is independent.
- Every sponsored item is labelled "Sponsored". Sponsors never see results early and can't remove or delay one.

## Get in touch
Email [hola@localagentbench.com](mailto:hola@localagentbench.com?subject=Sponsor) with the subject **Sponsor**.
