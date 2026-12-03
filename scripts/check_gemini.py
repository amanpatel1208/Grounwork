import asyncio
import sys

from backend.config import gemini_key, gemini_model
from backend.services.gemini import gemini_ping


async def main() -> None:
    if not gemini_key():
        print("GEMINI_API_KEY is not set. Add it to .env, then re-run `npm run check:gemini`.")
        return
    try:
        res = await gemini_ping()
        print(f'Gemini OK · model={res["model"]} · reply="{res["text"]}"')
    except Exception as exc:
        print(f"Gemini check failed for model {gemini_model()}: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
