import logging
from abc import ABC

from agent_framework import Agent

from wlh_agent.config import Settings
from wlh_agent.core.llm_clients import LLMClientFactory


class AgentRunError(RuntimeError):
    pass


class BaseAgent(ABC):
    name: str
    description: str
    instructions: str

    def __init__(self, settings: Settings, client_factory: LLMClientFactory | None = None):
        self.settings = settings
        self.client_factory = client_factory or LLMClientFactory(settings)
        self.logger = logging.getLogger(f"wlh_agent.{self.name}")

    async def run_prompt(self, prompt: str):
        errors: list[str] = []

        for provider in self.settings.llm_provider_order:
            try:
                self.logger.info("running provider=%s", provider)
                agent = Agent(
                    client=self.client_factory.create(provider),
                    name=self.name,
                    description=self.description,
                    instructions=self.instructions,
                )
                return await agent.run(prompt)
            except Exception as exc:
                message = f"{provider}: {exc}"
                errors.append(message)
                self.logger.warning("provider failed: %s", message)

        raise AgentRunError(
            f"{self.name} failed with all configured providers: {'; '.join(errors)}"
        )

