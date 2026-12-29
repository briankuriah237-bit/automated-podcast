# Legacy Local AI Brain — Retired from Daily Intelligence

Updated: 2026-12-29

The Qwen2.5 and DeepSeek GGUF stack is no longer used by the daily continuous research, audit, learning or autonomous code-repair workflows.

Those workflows now use the OpenAI Responses API through:
- `tools/openai_studio_brain.py` — GPT-6.2 Sol by default, with GPT-6.3 Astra available only after explicit approval.
- `tools/ai_brain_learning_cycle.py` — daily strategy, creative-direction and critic assessment.
- `tools/guarded_self_improvement.py` — repository-wide inspection and guarded code fixes after new regression tests, full test-suite success, static security checks and independent reviews.
- `tools/openai_research_engine.py` — OpenAI web-search discovery for current external research.

The legacy `tools/free_model_brain.py` remains in the repository for any separate project workflows or optional CPU experiments that still depend on it. It is not called by the two daily workflows above.

See [OpenAI Studio Intelligence](OPENAI_STUDIO_INTELLIGENCE.md) for the active architecture, model routing, permissions, costs, guardrails and remaining video/analytics limitations.
