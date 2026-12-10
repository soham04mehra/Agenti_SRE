import os
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

load_dotenv()

# Shared LLM instance for SRE reasoning
# Supports GROQ_API_KEY, GOOGLE_API_KEY (Gemini), and OPENAI_API_KEY with automatic fallbacks
groq_key = os.getenv("GROQ_API_KEY")
google_key = os.getenv("GOOGLE_API_KEY")
openai_key = os.getenv("OPENAI_API_KEY")

_candidates = []

if groq_key:
    _candidates.append(
        ChatOpenAI(
            model=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
            temperature=0.1,
            api_key=groq_key,
            base_url="https://api.groq.com/openai/v1",
        )
    )

if google_key:
    _candidates.append(
        ChatOpenAI(
            model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
            temperature=0.1,
            api_key=google_key,
            base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        )
    )

if openai_key:
    _candidates.append(
        ChatOpenAI(
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            temperature=0.1,
            api_key=openai_key,
        )
    )

if len(_candidates) > 1:
    llm = _candidates[0].with_fallbacks(_candidates[1:])
elif _candidates:
    llm = _candidates[0]
else:
    llm = ChatOpenAI(
        model="gpt-4o-mini",
        temperature=0.1,
        api_key="mock-key",
    )
