import os
from langchain_openai import ChatOpenAI

# Shared LLM instance for SRE reasoning
# Prefers GROQ_API_KEY (free tier via OpenAI-compatible endpoint), falls back to OPENAI_API_KEY
groq_key = os.getenv("GROQ_API_KEY")
openai_key = os.getenv("OPENAI_API_KEY")

if groq_key:
    llm = ChatOpenAI(
        model=os.getenv("GROQ_MODEL", "llama-3.1-8b-instant"),
        temperature=0.1,
        api_key=groq_key,
        base_url="https://api.groq.com/openai/v1",
    )
else:
    llm = ChatOpenAI(
        model="gpt-4o-mini",
        temperature=0.1,
        api_key=openai_key or "mock-key",
    )
