#!/usr/bin/env python3
"""
Simple script to test LLM Router with Ollama/llama3.2

Prerequisites:
1. LLM Router is running (docker compose up)
2. You have created an API key via the web UI (http://localhost:3001)
3. llama3.2 model is pulled (docker compose exec ollama ollama pull llama3.2)

Usage:
    python3 test_llm.py YOUR_API_KEY "Your message here"
    
    # Or use interactive mode:
    python3 test_llm.py YOUR_API_KEY
"""

import sys
import json
import urllib.request
import urllib.error


#def chat_completion(api_key: str, message: str, model: str = "llama3.2") -> str:
#def chat_completion(api_key: str, message: str, model: str = "gemma4") -> str:
def chat_completion(api_key: str, message: str, model: str = "deepseek-chat") -> str:
    """Send a chat completion request to the LLM Router"""
    
    url = "http://localhost:8000/v1/chat/completions"
    
    data = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": message}],
        "temperature": 0.7,
        "max_tokens": 500,
        "stream": False
    }).encode()
    
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}"
        },
        method="POST"
    )
    
    try:
        with urllib.request.urlopen(req, timeout=120) as response:
            result = json.loads(response.read())
            return result["choices"][0]["message"]["content"]
    except urllib.error.HTTPError as e:
        error_body = e.read().decode()
        print(f"❌ HTTP Error {e.code}: {error_body}")
        raise
    except Exception as e:
        print(f"❌ Error: {e}")
        raise


def interactive_mode(api_key: str):
    """Run interactive chat session"""
    print("🤖 LLM Router Test - Interactive Mode")
    print(f"   Model: llama3.2 (via Ollama)")
    print("   Type 'exit' or 'quit' to stop\n")
    
    conversation = []
    
    while True:
        try:
            user_input = input("You: ").strip()
            
            if user_input.lower() in ("exit", "quit", "q"):
                print("Goodbye!")
                break
            
            if not user_input:
                continue
            
            conversation.append({"role": "user", "content": user_input})
            
            print("Assistant: ", end="", flush=True)
            
            # Simple single-turn for now
            response = chat_completion(api_key, user_input)
            print(response)
            print()
            
            conversation.append({"role": "assistant", "content": response})
            
        except KeyboardInterrupt:
            print("\nGoodbye!")
            break
        except Exception as e:
            print(f"Error: {e}")


def main():
    if len(sys.argv) < 2:
        print("Usage:")
        print(f"  {sys.argv[0]} <API_KEY> [message]")
        print()
        print("Examples:")
        print(f"  {sys.argv[0]} sk-lr-xxx 'What is machine learning?'")
        print(f"  {sys.argv[0]} sk-lr-xxx           # Interactive mode")
        print()
        print("Get your API key from: http://localhost:3001 (API Keys page)")
        sys.exit(1)
    
    api_key = sys.argv[1]
    
    if len(sys.argv) > 2:
        # Single message mode
        message = " ".join(sys.argv[2:])
        print(f"You: {message}\n")
        print("Assistant: ", end="", flush=True)
        response = chat_completion(api_key, message)
        print(response)
    else:
        # Interactive mode
        interactive_mode(api_key)


if __name__ == "__main__":
    main()
