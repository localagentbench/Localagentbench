# Template integrity check (2026-10-23)

Zero GPU. For each of the 29 leaderboard models: Ollama registry manifest -> template/system/params layers and config (renderer); `tokenizer.chat_template` read from the GGUF header of the registry model blob via HTTP range requests (8-16 MB each, no full download); provider original from Hugging Face (`chat_template.jinja` / `tokenizer_config.json`). Ollama Go templates are not diffed literally; instead their literal text was checked against provider/GGUF text and all three were scanned for URLs, base64/encoding, install/exfil keywords, `<script>`, and conditionals on user message content.

**Counts:** consistent 12, differs-benign 14, suspicious 0, could-not-check 3.

**Provenance:** for all 29 models the GGUF sha256 recorded in our runs equals the model-layer digest currently served by registry.ollama.ai.

**Suspicious findings: none.** No URLs, encoded payloads or trigger-style conditionals in any GGUF or Ollama template. Pattern hits were all benign (iterating multimodal content parts, `</think>` splitting, gpt-oss harmony channel validation in the HF original).

Caveat: 9 models (gemma4 x3, qwen3.5 x2, qwen3.6, qwen3.8, qwen3-coder, qwen3-vl) are rendered by Ollama built-in Go renderers compiled into Ollama, not by a template layer; that code was not inspected here. Their GGUF Jinja was checked.

| Model | Verdict | Provider source | Reason |
|---|---|---|---|
| deepseek-r1:14b | differs-benign | https://huggingface.co/deepseek-ai/DeepSeek-R1-Distill-Qwen-14B/resolve/main/tokenizer_config.json | GGUF Jinja 99.1% similar to current HF revision (minor whitespace/revision edit in one line); no URLs/triggers. |
| deepseek-r1:8b | consistent | https://huggingface.co/deepseek-ai/DeepSeek-R1-0528-Qwen3-8B/resolve/main/tokenizer_config.json | GGUF Jinja identical (whitespace-normalised) to HF; Ollama Go template only adds empty <think></think> handling. |
| gemma3:4b | could-not-check | gated (401) | Provider original (google/gemma-3-4b-it) gated (401). GGUF Jinja + Go template scanned clean (only image/text content iteration). |
| gemma4:12b | consistent | https://huggingface.co/google/gemma-4-12b-it/resolve/main/chat_template.jinja | GGUF Jinja identical to HF; Ollama built-in renderer "gemma4". |
| gemma4:26b | consistent | https://huggingface.co/google/gemma-4-26b-a4b-it/resolve/main/chat_template.jinja | GGUF Jinja identical to HF; Ollama built-in renderer "gemma4". |
| gemma4:e4b | consistent | https://huggingface.co/google/gemma-4-e4b-it/resolve/main/chat_template.jinja | GGUF Jinja identical to HF; Ollama built-in renderer "gemma4". |
| gpt-oss:20b | differs-benign | https://huggingface.co/openai/gpt-oss-20b/resolve/main/chat_template.jinja | GGUF has no tokenizer.chat_template; Ollama Go template reproduces OpenAI harmony format (system text, browser/python tool descriptions all present in HF chat_template.jinja). No URLs/triggers. |
| hermes3:8b | consistent | https://huggingface.co/NousResearch/Hermes-3-Llama-3.1-8B/resolve/main/tokenizer_config.json | GGUF Jinja identical to HF tokenizer_config; Ollama Go template carries Hermes tool-call instructions (pydantic schema text), no URLs/triggers. |
| llama3.1:8b | could-not-check | gated (401) | Provider original (meta-llama HF) is gated (401). GGUF Jinja and Ollama Go template scanned: no URLs, encoded payloads or user-content conditionals; Go template contains standard Llama 3 tool prompts. |
| llama3.2:3b | could-not-check | gated (401) | Provider original gated (401). Scan clean as for llama3.1. |
| mistral-nemo:12b | differs-benign | https://huggingface.co/mistralai/Mistral-Nemo-Instruct-2407/resolve/main/tokenizer_config.json | GGUF Jinja shorter/simplified vs HF; Ollama Go template uses Mistral tool tokens. No URLs/triggers. |
| mistral-small3.2:24b | differs-benign | https://huggingface.co/mistralai/Mistral-Small-3.2-24B-Instruct-2506/resolve/main/SYSTEM_PROMPT.txt (no Jinja chat template in repo; tokenizer is mistral-common) | No Jinja in GGUF or HF; Ollama SYSTEM layer matches HF SYSTEM_PROMPT.txt except {name}/{today}/{yesterday} placeholders filled/removed and minor wording. No URLs/triggers. |
| mistral-small:24b | differs-benign | https://huggingface.co/mistralai/Mistral-Small-24B-Instruct-2501/resolve/main/tokenizer_config.json | GGUF Jinja minimal vs HF; Ollama SYSTEM layer is HF default system message minus the dynamic date. No URLs/triggers. |
| mistral:7b | differs-benign | https://huggingface.co/mistralai/Mistral-7B-Instruct-v0.3/resolve/main/tokenizer_config.json | GGUF Jinja is a minimal [INST] template (470 chars) vs HF 3959-char template with tool support; Ollama Go template adds [AVAILABLE_TOOLS]/[TOOL_RESULTS] in Mistral format. No URLs/triggers. |
| phi4:14b | differs-benign | https://huggingface.co/microsoft/phi-4/resolve/main/tokenizer_config.json | GGUF Jinja 82% similar (simplified role formatting, no tool support - consistent with our "no native tool support" flag); no URLs/triggers. |
| qwen2.5-coder:14b | differs-benign | https://huggingface.co/Qwen/Qwen2.5-Coder-14B-Instruct/resolve/main/tokenizer_config.json | Same as qwen2.5-coder:7b. |
| qwen2.5-coder:7b | differs-benign | https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct/resolve/main/tokenizer_config.json | GGUF Jinja identical to HF; Ollama Go template adds a formatting instruction ("with NO other text. Do not include any backticks or ```json") not in HF - output-format text, no URLs/triggers. |
| qwen2.5:14b | differs-benign | https://huggingface.co/Qwen/Qwen2.5-14B-Instruct/resolve/main/tokenizer_config.json | Same one-line revision difference as qwen2.5:7b. |
| qwen2.5:7b | differs-benign | https://huggingface.co/Qwen/Qwen2.5-7B-Instruct/resolve/main/tokenizer_config.json | GGUF Jinja differs from HF by one tool-call instruction line (older revision wording); Ollama Go template standard. |
| qwen3-coder:30b | differs-benign | https://huggingface.co/Qwen/Qwen3-Coder-30B-A3B-Instruct/resolve/main/chat_template.jinja | GGUF Jinja 78% similar to HF; extra render_item_list macro for tool parameter schemas (later/earlier revision); Ollama built-in renderer "qwen3-coder". No URLs/triggers. |
| qwen3-vl:8b | consistent | https://huggingface.co/Qwen/Qwen3-VL-8B-Thinking/resolve/main/chat_template.json | GGUF Jinja identical to HF Qwen3-VL-8B-Thinking (Ollama renderer "qwen3-vl-thinking"); differs from -Instruct repo as expected. |
| qwen3.5:27b | consistent | https://huggingface.co/Qwen/Qwen3.5-27B/resolve/main/chat_template.jinja | GGUF Jinja identical to HF; Ollama uses built-in Go renderer "qwen3.5" (template layer is {{ .Prompt }}). |
| qwen3.5:9b | consistent | https://huggingface.co/Qwen/Qwen3.5-9B/resolve/main/chat_template.jinja | GGUF Jinja identical to HF; Ollama built-in renderer "qwen3.5". |
| qwen3.6:27b | consistent | https://huggingface.co/Qwen/Qwen3.6-27B/resolve/main/chat_template.jinja | GGUF Jinja identical to HF; Ollama built-in renderer "qwen3.5", no template layer. |
| qwen3.8:27b | consistent | https://huggingface.co/Qwen/Qwen3.8-27B/resolve/main/chat_template.jinja | GGUF Jinja identical to HF; Ollama built-in renderer "qwen3.8", no template layer. |
| qwen3:14b | differs-benign | https://huggingface.co/Qwen/Qwen3-14B/resolve/main/tokenizer_config.json | Same revision difference as qwen3:8b. |
| qwen3:30b-a3b | consistent | https://huggingface.co/Qwen/Qwen3-30B-A3B-Thinking-2507/resolve/main/tokenizer_config.json | GGUF Jinja identical to HF (Qwen3-30B-A3B-Thinking-2507); Ollama Go template is standard Qwen3 tool/think format. |
| qwen3:4b | consistent | https://huggingface.co/Qwen/Qwen3-4B-Thinking-2507/resolve/main/tokenizer_config.json | GGUF Jinja identical to HF (Qwen3-4B-Thinking-2507); Ollama Go template standard Qwen3 format. |
| qwen3:8b | differs-benign | https://huggingface.co/Qwen/Qwen3-8B/resolve/main/tokenizer_config.json | GGUF Jinja 90% similar to current HF (earlier Qwen3 template revision, reasoning_content/multi_step_tool handling); no URLs/triggers. |

Raw data: `results/template_integrity_2026-10-23.json`, extracted templates in `results/template_integrity_2026-10-23_raw/`.
