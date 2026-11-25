
import asyncio
from services.vision_service import analyze_image


async def main():
    image_path = input("Enter the image path: ").strip()
    question = input("Enter your question: ").strip()

    try:
        answer = await analyze_image(image_path, question)

        print("\nQwen Vision Response:")
        print("---------------------")
        print(answer)

    except Exception as error:
        print("\nImage analysis failed:")
        print(error)


if __name__ == "__main__":
    asyncio.run(main())
