"""
Startup checks for LLM Router backend
Ensures dependencies are ready before starting
"""
import asyncio
import httpx
import os

LITELLM_PROXY_URL = os.getenv("LITELLM_PROXY_URL", "http://litellm-proxy:4000")
LITELLM_MASTER_KEY = os.getenv("LITELLM_MASTER_KEY", "sk-litellm-master")


async def wait_for_litellm(max_retries: int = 30, delay: float = 2.0):
    """Wait for LiteLLM proxy to be ready"""
    print("Waiting for LiteLLM proxy to be ready...")
    
    for i in range(max_retries):
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{LITELLM_PROXY_URL}/health",
                    headers={"Authorization": f"Bearer {LITELLM_MASTER_KEY}"},
                    timeout=5.0
                )
                if response.status_code == 200:
                    print(f"✅ LiteLLM is ready after {i + 1} attempts")
                    return True
        except Exception:
            pass
        
        if i < max_retries - 1:
            await asyncio.sleep(delay)
    
    print(f"⚠️ LiteLLM not ready after {max_retries} attempts, continuing anyway...")
    return False
