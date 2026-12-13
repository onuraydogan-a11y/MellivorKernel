# Enterprise provider expansion

Status: proposed implementation plan; no new adapter is certified by this document.

P0: Amazon Bedrock (Converse), Azure OpenAI, Google Vertex AI. P1: Mistral, DeepSeek, xAI, Cohere, Groq, Together AI, Fireworks AI, OpenRouter. P2: Hugging Face, IBM watsonx.ai, NVIDIA NIM, Ollama, vLLM, LM Studio.

Reuse OpenAI-compatible protocol adapters only where verified; do not assume identical authentication, tool calling, streaming or usage semantics. Existing LocalProvider already supports a subset of compatible endpoints. Cloud-native adapters use optional dependencies and caller-owned credentials. Never silently fall back across regions or providers.

For each provider validate authentication, endpoint and region configuration, model identifiers, health-call costs, text and tool capabilities, errors, timeout, token usage provenance, pricing categories and security policy enforcement. Unknown usage is not zero. Add mocked contract tests and explicit opt-in live interoperability tests before certification. No secrets or prompt contents in metering records. Maintain public API compatibility and require ADR review for new dependencies or contracts.

Provider-specific model lists and prices are configuration, not hard-coded kernel constants. Additional providers can be registered through existing provider contracts.
