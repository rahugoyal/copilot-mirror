from langchain_groq import ChatGroq

def create_model(
        temperature: float = 0.0,
        max_tokens: int = 1000
) -> ChatGroq:
    return ChatGroq(
        temperature=temperature,
        max_tokens=max_tokens,
        model="openai/gpt-oss-120b",
        timeout=30,
        max_retries=2
    )

