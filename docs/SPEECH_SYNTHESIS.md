# Speech Synthesis (`rain.voice.tts_provider`)

`RegistryGatedTtsProvider` exposes a unified `BaseTtsProvider` contract and fails closed (`TtsRuntimeUnavailableError`) when no verified TTS backend/weights are installed. RAIN never fabricates AI speech synthesis.
