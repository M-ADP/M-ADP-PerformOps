import asyncio
import sys
from dotenv import load_dotenv

load_dotenv()
sys.path.insert(0, ".")


async def test_nova():
    print("=== NovaLLM 테스트 ===")
    from src.infra.llm.nova import NovaLLM

    llm = NovaLLM(template="안녕하세요! 한 문장으로 짧게 답해주세요: {question}")
    result = await llm.chat(variables=["오늘 날씨가 좋네요. 뭘 하면 좋을까요?"])
    print(f"응답: {result}")


async def test_openrouter():
    print("=== OpenRouterLLM 테스트 ===")
    from src.infra.llm.openrouter import OpenRouterLLM

    llm = OpenRouterLLM(template="안녕하세요! 한 문장으로 짧게 답해주세요: {question}")
    result = await llm.chat(variables=["오늘 날씨가 좋네요. 뭘 하면 좋을까요?"])
    print(f"응답: {result}")


async def main():
    args = sys.argv[1:]
    target = args[0] if args else "nova"

    if target == "nova":
        await test_nova()
    elif target == "openrouter":
        await test_openrouter()
    elif target == "all":
        await test_nova()
        await test_openrouter()
    else:
        print(f"알 수 없는 대상: {target}")
        print("사용법: python test_llm.py [nova|openrouter|all]")


if __name__ == "__main__":
    asyncio.run(main())
