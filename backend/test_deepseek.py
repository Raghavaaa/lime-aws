#!/usr/bin/env python3
"""Test DeepSeek API directly."""

import os
import sys
from pathlib import Path

# Load .env
from dotenv import load_dotenv
env_path = Path(__file__).parent / ".env"
load_dotenv(dotenv_path=env_path)

api_key = os.getenv("DEEPSEEK_API_KEY", "")
print(f"API Key loaded: {api_key[:15] if api_key else 'NOT FOUND'}...")

if not api_key:
    print("ERROR: No API key found in .env")
    sys.exit(1)

import httpx
import asyncio

async def test():
    url = "https://api.deepseek.com/chat/completions"

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            url,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": "deepseek-chat",
                "messages": [{"role": "user", "content": "Say hello in one sentence"}],
                "max_tokens": 50,
            },
        )

        print(f"Status: {response.status_code}")
        print(f"Response: {response.text[:500]}")

asyncio.run(test())
