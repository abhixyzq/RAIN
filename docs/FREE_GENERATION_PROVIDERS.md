# Free Cloud Generation Providers Evaluation

- **Groq / OpenRouter / Gemini:** Configured for free-tier **text** inference (`openrouter/free` verified at `$0.00`). Text inference access does **not** grant free image or video generation.
- **Policy:** `GenerationFirewall` blocks unknown pricing (`UNKNOWN_PRICING_BLOCKED`) and paid models (`PAID_MODEL_BLOCKED`), never rotating accounts or scraping consumer UIs.
