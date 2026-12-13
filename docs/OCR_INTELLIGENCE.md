# OCR & Landmark Intelligence (`rain.visual.ocr_engine`)

- `get_ocr_status()` dynamically probes `rapidocr_onnxruntime`, `pytesseract`, and `mediapipe`. On the current host all three are `false`, so `english_ocr_status`, `hindi_ocr_status`, and `landmarks_status` are reported as `UNVERIFIED`.
- `sanitize_ocr_text` and `make_ocr_observation(..., untrusted_data=True)` strip prompt-injection and shell metacharacters from any recognized on-screen text.
