# AI-527: The default model of `gemini-api` is closed to new users

**AI Play / rt-play providers** · fixed, checked with the provider

`gemini-2.5-flash-lite` answered 404: "no longer available to new users". It was the default decision model of the `gemini-api` provider
(`src/vibqa/rt_play/providers.py`).

Fixed: the defaults are now `gemini-3.5-flash-lite` for decisions and `gemini-pro-latest` for plans. Each of them, and the suggested
`gemini-3.8-flash`, answered one test question on 2026-12-25 (0.6, 4.4 and 2.3 seconds).
