from ollama import chat

response = chat(
    model="qwen2.5-coder:1.5b",
    messages=[
        {
            "role": "user",
            "content": """
            Complete this Python code.
            Return only the missing code.
            
            def add(a, b):
                return 
            """
        }
    ]
)

print(response.message.content)