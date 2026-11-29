from openai import OpenAI


RECOMMENDATION_SCHEMA = {
    "type": "object",
    "properties": {
        "decision": {
            "type": "string",
            "enum": [
                "TRADE",
                "NO_TRADE",
            ],
        },
        "symbol": {
            "type": [
                "string",
                "null",
            ],
            "enum": [
                "SPY",
                None,
            ],
        },
        "expiration": {
            "type": [
                "string",
                "null",
            ],
        },
        "buy_strike": {
            "type": [
                "string",
                "null",
            ],
        },
        "sell_strike": {
            "type": [
                "string",
                "null",
            ],
        },
        "contracts": {
            "type": [
                "integer",
                "null",
            ],
            "enum": [
                1,
                None,
            ],
        },
        "option_type": {
            "type": [
                "string",
                "null",
            ],
            "enum": [
                "call",
                "put",
                None,
            ],
        },
        "rationale": {
            "type": "string",
        },
    },
    "required": [
        "decision",
        "symbol",
        "expiration",
        "buy_strike",
        "sell_strike",
        "contracts",
        "option_type",
        "rationale",
    ],
    "additionalProperties": False,
}


class OpenAIRecommendationModel:
    def __init__(
        self,
        *,
        client,
        model: str = "gpt-5.6-terra",
        schema_name: str = "spread_recommendation",
        schema: dict = RECOMMENDATION_SCHEMA,
    ):
        self.client = client
        self.model = model
        self.schema_name = schema_name
        self.schema = schema

    def __call__(
        self,
        prompt: str,
    ) -> str:
        try:
            response = (
                self.client.responses.create(
                    model=self.model,
                    input=prompt,
                    text={
                        "format": {
                            "type": "json_schema",
                            "name": self.schema_name,
                            "schema": self.schema,
                            "strict": True,
                        }
                    },
                    store=False,
                )
            )
        except Exception as error:
            raise ValueError(
                "ai_model_request_failed"
            ) from error

        output_text = (
            response.output_text
        )

        if (
            not isinstance(
                output_text,
                str,
            )
            or not output_text.strip()
        ):
            raise ValueError(
                "ai_model_empty_response"
            )

        return output_text


def create_openai_recommendation_model(*, api_key=None):
    if api_key is not None:
        return OpenAIRecommendationModel(
            client=OpenAI(
                api_key=api_key, base_url="https://api.openai.com/v1",
                timeout=15.0, max_retries=0,
            ),
        )
    return OpenAIRecommendationModel(
        client=OpenAI(),
    )
