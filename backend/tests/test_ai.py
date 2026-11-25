import asyncio
from services.ai_service import generate_response


async def main():
    prompt = "Explain what FastAPI is in 3 simple points."

    response = await generate_response(prompt)

    print("\nGPT-OSS 20B Response:")
    print(response)


if __name__ == "__main__":
    asyncio.run(main())