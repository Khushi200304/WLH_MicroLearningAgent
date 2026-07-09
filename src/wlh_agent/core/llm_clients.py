import inspect

from agent_framework.openai import OpenAIChatClient

from wlh_agent.config import Settings


class LLMClientFactory:
    def __init__(self, settings: Settings):
        self.settings = settings

    def create(self, provider: str) -> OpenAIChatClient:
        provider = provider.lower()
        if provider == "ollama":
            return self._create_openai_compatible_client(
                api_key="ollama",
                base_url=self.settings.ollama_base_url,
                model=self.settings.ollama_model,
            )
        if provider == "groq":
            if not self.settings.groq_api_key:
                raise RuntimeError(
                    "GROQ_API_KEY is missing. Add it to .env or set it in the environment."
                )
            return self._create_openai_compatible_client(
                api_key=self.settings.groq_api_key,
                base_url=self.settings.groq_base_url,
                model=self.settings.groq_model,
            )
        raise ValueError(f"Unsupported LLM provider: {provider}")

    @staticmethod
    def _create_openai_compatible_client(
        api_key: str,
        base_url: str,
        model: str,
    ) -> OpenAIChatClient:
        model_parameter = "model_id"
        if "model" in inspect.signature(OpenAIChatClient).parameters:
            model_parameter = "model"

        return OpenAIChatClient(
            api_key=api_key,
            base_url=base_url,
            **{model_parameter: model},
        )

